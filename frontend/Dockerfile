# =============================================================================
# Frontend Dockerfile - Multi-stage build for production
# =============================================================================

# -----------------------------------------------------------------------------
# Stage 1: Dependencies
# -----------------------------------------------------------------------------
FROM node:26-alpine AS deps

WORKDIR /app

# Install dependencies based on the preferred package manager
COPY package.json package-lock.json* ./
RUN npm ci

# -----------------------------------------------------------------------------
# Stage 2: Build
# -----------------------------------------------------------------------------
FROM node:26-alpine AS builder

WORKDIR /app

# Copy dependencies
COPY --from=deps /app/node_modules ./node_modules
COPY . .

# Create public folder if it doesn't exist (required for Next.js standalone)
RUN mkdir -p public

# Build arguments for API URL (can be overridden at build time)
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL}

# Optional: Cloudflare Turnstile site key. When set, the frontend skips the
# runtime /config round-trip and starts loading the Turnstile widget on first
# paint. The site key is public — only the matching secret key (used by the
# backend to verify tokens) must stay private.
ARG NEXT_PUBLIC_TURNSTILE_SITE_KEY=
ENV NEXT_PUBLIC_TURNSTILE_SITE_KEY=${NEXT_PUBLIC_TURNSTILE_SITE_KEY}

# Optional: Support-Us donate URL base (BITB-157). Next.js inlines NEXT_PUBLIC_*
# at build time, so it must be a build arg. Empty => donateUrl.ts falls back to
# the live Ko-fi page.
ARG NEXT_PUBLIC_DONATE_URL=
ENV NEXT_PUBLIC_DONATE_URL=${NEXT_PUBLIC_DONATE_URL}

# iPhone/iPad launch switch (BITB-539), baked in at build time. Empty => the site
# says "coming soon"; an https://apps.apple.com/.../id<digits> link => "live".
# The second is the last day (YYYY-MM-DD) of the homepage launch banner.
ARG NEXT_PUBLIC_APP_STORE_URL=
ENV NEXT_PUBLIC_APP_STORE_URL=${NEXT_PUBLIC_APP_STORE_URL}
ARG NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL=
ENV NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL=${NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL}

# BITB-080 follow-up chips, web-only rollout. Next.js inlines NEXT_PUBLIC_* at
# build time, so the flag must arrive as a build arg: azure-deploy.yml reads
# web_follow_ups_enabled from deployment/terraform.tfvars and passes it here.
# Anything other than "true" (or unset) keeps the chips hidden
# (frontend/src/lib/featureFlags.ts -> followUpsEnabled()).
ARG NEXT_PUBLIC_FOLLOW_UPS_ENABLED=
ENV NEXT_PUBLIC_FOLLOW_UPS_ENABLED=${NEXT_PUBLIC_FOLLOW_UPS_ENABLED}

# Per-build cache-busting id (BITB-102). Consumed by scripts/generate-build-info.mjs
# at prebuild and written to public/build-info.json, which the client reads to
# register /sw.js?v=<id>. A changed id renames the service worker's shell cache,
# so a deploy cannot pin an installed user to a stale shell. CI passes the deploy
# SHA; an empty value falls back to a dev-<timestamp> id.
ARG NEXT_PUBLIC_BUILD_ID=
ENV NEXT_PUBLIC_BUILD_ID=${NEXT_PUBLIC_BUILD_ID}

# BITB-485: "true" enforces the full Content-Security-Policy; otherwise it is only
# report-only. Response headers are fixed at build time (securityHeaders.js).
ARG CSP_ENFORCE=
ENV CSP_ENFORCE=${CSP_ENFORCE}

# Build the application
RUN npm run build

# -----------------------------------------------------------------------------
# Stage 3: Production image
# -----------------------------------------------------------------------------
FROM node:26-alpine AS production

WORKDIR /app

# Create non-root user for security
RUN addgroup --system --gid 1001 nodejs && \
    adduser --system --uid 1001 nextjs

# Copy necessary files from builder
COPY --from=builder /app/public ./public
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static

# Set correct permissions
RUN chown -R nextjs:nodejs /app

# Switch to non-root user
USER nextjs

# Expose port
EXPOSE 3000

# Set environment variables
ENV NODE_ENV=production
ENV PORT=3000
ENV HOSTNAME="0.0.0.0"

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD wget --no-verbose --tries=1 --spider http://localhost:3000/ || exit 1

# Run the application
CMD ["node", "server.js"]
