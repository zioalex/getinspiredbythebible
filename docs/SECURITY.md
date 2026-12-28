# Security Architecture

This document describes the security measures implemented to protect the Vox Quieta API from abuse.

## Overview

The application implements a layered security approach:

```text
┌─────────────────────────────────────────────────────────────┐
│                    Cloudflare Edge                          │
│  • DDoS Protection                                          │
│  • Bot Fight Mode                                           │
│  • WAF Rules                                                │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                 Cloudflare Turnstile                        │
│  • Invisible bot detection                                  │
│  • No CAPTCHAs or puzzles                                   │
│  • Token verification on API calls                          │
└─────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                   Backend API                               │
│  • Rate limiting (per-IP, per-session)                      │
│  • Content filtering (profanity, spam, URLs)                │
│  • Input validation (length, format)                        │
└─────────────────────────────────────────────────────────────┘
```

## Cloudflare Turnstile

Turnstile is an invisible CAPTCHA alternative that verifies visitors are human without user friction.

### How It Works

1. **Frontend loads Turnstile widget** (invisible mode)
2. **Browser runs silent challenges** (proof-of-work, behavioral analysis)
3. **Token generated** for valid browsers
4. **Token sent with API requests** in `X-Turnstile-Token` header
5. **Backend verifies token** with Cloudflare API

### Setup Instructions

1. **Create Turnstile Widget**
   - Go to [Cloudflare Dashboard](https://dash.cloudflare.com/?to=/:account/turnstile)
   - Create a new widget with "Invisible" mode
   - Note the **Site Key** (public) and **Secret Key** (private)

2. **Configure Backend**

   ```bash
   # In api/.env
   TURNSTILE_ENABLED=true
   TURNSTILE_SECRET_KEY=0x...your-secret-key...
   TURNSTILE_SITE_KEY=0x...your-site-key...
   ```

3. **Deploy**
   - Backend will start verifying tokens on protected endpoints
   - Frontend automatically fetches site key from `/config` endpoint

### Test Keys (Development)

For local development, use Cloudflare's test keys:

| Key Type | Value | Behavior |
|----------|-------|----------|
| Site Key | `1x00000000000000000000AA` | Always passes (invisible) |
| Secret Key | `1x0000000000000000000000000000000AA` | Always passes |
| Secret Key | `2x0000000000000000000000000000000AA` | Always fails |
| Secret Key | `3x0000000000000000000000000000000AA` | Forces interactive |

### Protected Endpoints

Turnstile verification is required for:

- `POST /api/v1/chat` - Chat messages
- `POST /api/v1/chat/stream` - Streaming chat
- `POST /api/v1/feedback` - Feedback submission
- `POST /api/v1/feedback/contact` - Contact form
- `POST /api/v1/church/search` - Church finder

Skipped endpoints (no verification needed):

- `GET /health` - Health checks
- `GET /docs` - API documentation
- `GET /config` - Configuration (includes site key)
- `GET /` - Root info

### Error Responses

When Turnstile verification fails:

```json
{
  "error": "Bot verification required",
  "message": "Please complete the security check",
  "code": "TURNSTILE_REQUIRED"
}
```

```json
{
  "error": "Bot verification failed",
  "message": "Invalid token",
  "code": "TURNSTILE_FAILED"
}
```

### Fail-Open Behavior

A Cloudflare outage should not break the app, but a refused token stays refused.

| Answer from siteverify | Request |
|------------------------|---------|
| Success | allowed |
| `success: false` | rejected (403) |
| HTTP 4xx other than 408 and 429 | rejected (403) |
| HTTP 408, 429 or 5xx, timeout, connection error, unreadable answer | allowed |

The last row counts as a failure. The 5th failure in a row is refused, and for the next
30 s the API refuses requests without calling siteverify. It then tries again.

A wrong or missing secret also rejects requests. It is logged at ERROR: look for
"check our configuration" (error codes `missing-input-secret` or
`invalid-input-secret`, or HTTP 401 or 403).

## Rate Limiting

Rate limiting prevents abuse by restricting request frequency.

### Client IP trust model

Per-IP limits, the local-only gate (`/health`, `/debug/embeddings`) and Turnstile `remoteip` all use
one resolver, `api/utils/client_ip.py` (BITB-297). Headers are client-forgeable, so:

- The chain is `X-Forwarded-For` entries plus the socket peer, walked **right to left**; every hop inside
  `TRUSTED_PROXY_CIDRS` is skipped and the first untrusted entry is the client.
- Default trusted networks: loopback, RFC 1918, `100.64.0.0/10`, `fc00::/7` and Cloudflare's published ranges.
- `CF-Connecting-IP` is only a fallback when every hop is trusted and the last forwarded hop is a Cloudflare
  address, and only if it names a non-proxy address.
- A request that passed a Cloudflare hop never resolves to a loopback or private address: if nothing to the
  left of that hop is a plausible client, the Cloudflare hop itself is returned.
- The local-only gate additionally rejects every request that carries a forwarded-for header: local
  callers connect directly.
- `X-Real-IP` is ignored; an unparseable entry is treated as an untrusted client, never as local. Repeated
  header lines are joined. With no socket peer the header is not believed at all.
- `TRUSTED_PROXY_CIDRS` cannot be empty or contain a network broader than `/8` (IPv4) or `/7` (IPv6).
- **Residual risk (BITB-308):** the Container Apps FQDN is reachable without Cloudflare. A sender on a
  Cloudflare address (for example a Worker) is a trusted hop, so it may be able to present a forged *public*
  client address and dodge per-IP limits. It cannot pass the local-only gate. The fix is origin lock-down.
- Verify the real chain in production: `GET /api/v1/admin/request-chain` with `X-Monitor-Probe-Secret`
  (through `api.voxquieta.org` and the Container Apps FQDN); adjust `TRUSTED_PROXY_CIDRS` if it differs.

### Limits

| Scope | Default | Configuration |
|-------|---------|---------------|
| Per IP/minute | 20 | `RATE_LIMIT_REQUESTS_PER_MINUTE` |
| Per session/minute | 10 | `RATE_LIMIT_REQUESTS_PER_SESSION_MINUTE` |
| Session lifetime | 100 | `RATE_LIMIT_SESSION_MAX_REQUESTS` |

Who counts as one caller (BITB-482): an IPv4 address, or an IPv6 `/64` network, because one IPv6
connection normally owns a whole `/64`. Turnstile, the logs and the local-only gate keep the full address.

Total ceiling on paid calls (BITB-482): `/scripture/search` and `/chat/finalize` can cost money and have no
Turnstile check, so all callers together share `RATE_LIMIT_OPEN_PAID_PER_MINUTE` (default 60, across
replicas; `0` switches these paid calls off). Above it nobody gets an error:

- search answers with a plain text search in the requested translation. It needs every word to match, so
  long questions, and Chinese text without spaces, often return no verses;
- finalize returns verses and citations as usual, without generated follow-up chips.

Each skipped call counts in `open_paid_calls.skipped_total`, and reaching the ceiling raises the
`open-paid-calls-ceiling` alert. While the shared store keeps failing, these paid
calls are skipped too; the first few failures are counted per replica in memory instead.

How the limiter treats bad input and outages (BITB-480):

- A session ID outside the allowed format counts as no session ID; the per-IP limit still applies.
- If the shared Postgres store keeps failing, chat and the other limited routes answer `429` until it
  recovers. A value that Postgres merely rejects does not count as a failure.
- `POST /crisis-resources` has its own per-IP limit, counted in memory per replica, so a database
  problem never blocks the lookup of a crisis line.

**Error Response (429):**

```json
{
  "error": "Rate limit exceeded",
  "retry_after": 60
}
```

## Content Filtering

Content filtering blocks inappropriate messages.

### Filters

| Filter | Default | Configuration |
|--------|---------|---------------|
| Profanity | Enabled | `CONTENT_FILTER_BLOCK_PROFANITY` |
| Spam (repeated chars) | Enabled | `CONTENT_FILTER_BLOCK_SPAM` |
| URLs | Blocked | `CONTENT_FILTER_MAX_URLS=0` |
| Max repeated chars | 5 | `CONTENT_FILTER_MAX_REPEATED_CHARS` |

**Error Response (400):**

```json
{
  "error": "Message blocked",
  "message": "Message contains inappropriate language"
}
```

## Input Validation

All inputs are validated before processing.

### Message Limits

| Constraint | Value | Configuration |
|------------|-------|---------------|
| Max length | 500 chars | `MAX_MESSAGE_LENGTH` |
| Min length | 1 char | Hardcoded |
| History entries kept | Last 10 (older ones dropped before validation) | `MAX_CONVERSATION_HISTORY` |
| History entry max length | 8000 chars (longer entries are truncated, not rejected) | `MAX_HISTORY_MESSAGE_LENGTH` |
| History entry roles | `user` or `assistant` only (anything else is rejected with `422`) | Hardcoded |
| Request body max | 1 MiB (larger requests get `413` `request_too_large`) | `MAX_REQUEST_BODY_BYTES` |
| Session ID format | Alphanumeric + `-_` | Regex pattern |
| Session ID max length | 64 chars | Hardcoded |
| `X-Request-ID` | At most 64 letters, digits, `.`, `_`, `-` (anything else is replaced by a new UUID) | Hardcoded |

## CORS Configuration

Cross-Origin Resource Sharing is configured to only allow trusted origins.

### Allowed Origins

- `https://voxquieta.org` (production, configurable via `PRODUCTION_FRONTEND_URL`)
- Additional origins via `CORS_ORIGINS` environment variable
- `http://localhost:3000` / `:3001` and `http://127.0.0.1:3000` / `:3001` **only** when
  `DEBUG=true` or `CORS_ALLOW_LOCALHOST=true` (local compose files and the CI
  integration job set the latter; never set it in production) (BITB-307)

Allowed methods are `GET, POST, OPTIONS`; allowed request headers are an explicit list
(`Content-Type, Accept, Accept-Language, X-Turnstile-Token, X-Monitor-Probe-Secret,
X-Request-ID`); credentials are not allowed (no client sends cookies; the session id
travels in the request body).

### Public config and diagnostics (BITB-307)

`GET /config` publishes only what clients read (message/session limits, `tts_enabled`,
Turnstile site key). LLM/embedding provider and model and telemetry state are served by
`GET /api/v1/admin/config`, which requires the `X-Monitor-Probe-Secret` header. Upstream
LLM provider failures return a generic `503` ("The AI service is temporarily
unavailable."); the full exception is logged server-side only.

## Browser security headers

The web app sends these with its pages and files (`frontend/securityHeaders.js`, BITB-485);
`/_next/image` sends its own stricter Content-Security-Policy instead:

- `X-Content-Type-Options: nosniff`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Strict-Transport-Security: max-age=86400` (one day at first, no `includeSubDomains`, no
  `preload`; BITB-525 raises it)
- `X-Frame-Options: DENY`
- `Content-Security-Policy: frame-ancestors 'none'; base-uri 'self'; object-src 'none'`
- `Content-Security-Policy-Report-Only`: the full policy (scripts, styles, images, connections,
  frames, workers)

The full policy is **report-only** by default: the browser logs violations in its console and
blocks nothing. No report endpoint is configured, so violations are not collected.

**Enforce it:** build the frontend with the build arg `CSP_ENFORCE=true` (`frontend/Dockerfile`;
the deploy workflow does not pass it yet, BITB-525). The full policy then replaces both CSP headers.
Headers are fixed at build time, as is the API origin (`NEXT_PUBLIC_API_URL`).

**Add a new outside host:** add it to the matching directive in `frontend/securityHeaders.js`
(`script-src`, `connect-src`, `img-src`, `frame-src`, ...), update
`frontend/src/test/security-headers.test.ts`, and run `e2e/security-headers.spec.ts` against an
enforcing build. The API responses and anything Cloudflare adds are not covered here.

## Cloudflare Additional Protection

Enable these in your Cloudflare dashboard for extra protection:

1. **Bot Fight Mode** (Free)
   - Security → Bots → Bot Fight Mode → On

2. **Rate Limiting Rules** (Free tier: 1 rule)
   - Security → WAF → Rate limiting rules
   - Example: 100 requests per 10 seconds per IP

3. **Firewall Rules** (Free tier: 5 rules)
   - Block known bad actors
   - Challenge suspicious traffic

## Environment Variables Summary

```bash
# Turnstile (Bot Protection)
TURNSTILE_ENABLED=true
TURNSTILE_SECRET_KEY=0x...
TURNSTILE_SITE_KEY=0x...
TURNSTILE_SKIP_PATHS=/health,/docs,/openapi.json,/config,/

# Rate Limiting
RATE_LIMIT_ENABLED=true
RATE_LIMIT_REQUESTS_PER_MINUTE=20
RATE_LIMIT_REQUESTS_PER_SESSION_MINUTE=10
RATE_LIMIT_SESSION_MAX_REQUESTS=100
RATE_LIMIT_OPEN_PAID_PER_MINUTE=60

# Content Filtering
CONTENT_FILTER_ENABLED=true
CONTENT_FILTER_BLOCK_PROFANITY=true
CONTENT_FILTER_BLOCK_SPAM=true
CONTENT_FILTER_MAX_REPEATED_CHARS=5
CONTENT_FILTER_MAX_URLS=0

# Input Limits
MAX_MESSAGE_LENGTH=500
MAX_HISTORY_MESSAGE_LENGTH=8000
MAX_REQUEST_BODY_BYTES=1048576

# CORS
CORS_ORIGINS=https://custom-domain.com
CORS_ALLOW_LOCALHOST=false  # true only for local dev / CI

# Logging
SECURITY_LOG_VIOLATIONS=true
```

## Monitoring

Security violations are logged with the following format:

```json
{
  "level": "WARNING",
  "message": "Security violation detected",
  "violation_type": "rate_limit_ip",
  "ip_address": "x.x.x.x",
  "session_id": "...",
  "details": "IP rate limit exceeded"
}
```

Monitor for high violation rates which may indicate an attack.

## Future Improvements

Documented in `docs/task.md`:

- API key authentication for additional layer
- Session-based tracking with CAPTCHA on limits
- Enhanced Cloudflare WAF rules
