# Common Issues & Solutions

> Environment startup issues (missing `.env.*` files, prod-DB firewall, ACR
> login, GPU errors) are covered in
> [LOCAL_DEVELOPMENT.md → Troubleshooting](LOCAL_DEVELOPMENT.md#troubleshooting).

## Permission Errors

### Problem: `EACCES: permission denied` when running `make setup-dev`

**Symptom:**

```bash
npm ERR! Error: EACCES: permission denied, mkdir '/home/user/project/frontend/node_modules/@types'
```

**Cause:**
Docker (or another process run with `sudo`) created files/folders owned by `root`.

**Solution 1 - Quick Fix:**

```bash
# Remove root-owned directories
sudo rm -rf frontend/node_modules frontend/.next

# Run setup again
make setup-dev
```

**Solution 2 - Use Makefile:**

```bash
# The Makefile now auto-detects and fixes this
make setup-dev  # Will automatically fix permissions if needed
```

**Solution 3 - Manual Fix:**

```bash
# Fix ownership of existing directories
make fix-permissions

# Then continue
make setup-dev
```

**Prevention:**
Never run `npm install` or `docker-compose` with `sudo` in the project directory.

---

## Virtual Environment Issues

### Problem: `python: command not found`

**Solution:**

```bash
# Use python3 instead
python3 -m venv .venv

# Or update Makefile PYTHON_VERSION variable
PYTHON_VERSION := python3.14  # must match .python-version
```

### Problem: Virtual environment not activating

**Symptom:**

```bash
source .venv/bin/activate
# No (.venv) in prompt
```

**Solutions:**

```bash
# 1. Check if venv exists
ls -la .venv/bin/activate

# 2. Recreate if corrupted
make clean-all
make venv

# 3. Use absolute path
source /full/path/to/project/.venv/bin/activate
```

### Problem: `ModuleNotFoundError` even after installation

**Solution:**

```bash
# Verify you're using venv Python
which python  # Should show .venv/bin/python

# If not, activate venv
source .venv/bin/activate

# Or use Makefile (automatic)
make test  # Uses .venv automatically
```

---

## Docker Issues

### Problem: Docker containers created as root

**Symptom:**
Containers create files owned by `root:root` in mounted volumes.

**Solution:**

```bash
# Add user mapping to docker-compose.yml
services:
  frontend:
    user: "${UID}:${GID}"  # Use host user ID

# Set in .env file
UID=1000
GID=1000

# Or find your IDs
id -u  # Your UID
id -g  # Your GID
```

### Problem: Docker volumes persist old data

**Solution:**

```bash
# Clean Docker volumes
docker compose down -v

# Remove specific volumes
docker volume ls
docker volume rm <volume_name>

# Nuclear option (removes ALL Docker data)
docker system prune -a --volumes
```

---

## Pre-Commit Hook Issues

### Problem: Pre-commit hooks not running

**Solution:**

```bash
# Reinstall hooks
make install-hooks

# Or manually
source .venv/bin/activate
pre-commit install
pre-commit install --hook-type commit-msg
```

### Problem: `pre-commit: command not found`

**Solution:**

```bash
# Install in venv
source .venv/bin/activate
pip install pre-commit

# Or use Makefile
make install-hooks
```

### Problem: Hooks run forever / timeout

**Solution:**

```bash
# Clean pre-commit cache
pre-commit clean

# Update hooks
pre-commit autoupdate

# Reinstall
pre-commit uninstall
pre-commit install
```

---

## Node.js / Frontend Issues

### Problem: `npm ERR! code ERESOLVE` dependency conflicts

**Solution:**

```bash
# Clear npm cache
cd frontend
npm cache clean --force

# Remove lock file and node_modules
rm -rf node_modules package-lock.json

# Fresh install
npm install
```

### Problem: Next.js build fails

**Symptoms:**

```bash
Error: ENOENT: no such file or directory
```

**Solution:**

```bash
# Clean Next.js cache
cd frontend
rm -rf .next

# Rebuild
npm run build
```

### Problem: TypeScript errors in editor but build succeeds

**Solution:**

```bash
# Restart TypeScript server in VS Code
# Ctrl+Shift+P → "TypeScript: Restart TS Server"

# Or rebuild
cd frontend
npx tsc --noEmit
```

---

## Python / Backend Issues

### Problem: Import errors when running tests

**Solution:**

```bash
# Ensure pytest is in venv
source .venv/bin/activate
pip install pytest pytest-asyncio

# Or use Makefile
make test-backend
```

### Problem: Database connection errors

**Symptom:**

```bash
sqlalchemy.exc.OperationalError: could not connect to server
```

**Solution:**

```bash
# Check PostgreSQL is running
docker compose ps postgres

# Start if needed
docker compose up -d postgres

# Check connection
docker compose exec postgres pg_isready -U bible -d bibledb

# View logs
docker compose logs postgres
```

### Problem: `ruff: command not found`

**Solution:**

```bash
# Install in venv
source .venv/bin/activate
pip install ruff

# Or use Makefile (automatic)
make lint  # Uses .venv/bin/ruff automatically
```

---

## Git Issues

### Problem: Large files rejected by pre-commit

**Symptom:**

```bash
- hook id: check-added-large-files
- exit code: 1
File exceeds 1000 KB
```

**Solution:**

```bash
# Option 1: Remove the large file
git rm --cached path/to/large/file

# Option 2: Use Git LFS
git lfs install
git lfs track "*.pdf"
git add .gitattributes

# Option 3: Skip check (emergency only)
SKIP=check-added-large-files git commit -m "..."
```

### Problem: Secrets detected in commit

**Symptom:**

```bash
Detect secrets...........................Failed
- hook id: detect-secrets
```

**Solution:**

```bash
# Option 1: Remove the secret
# Edit the file and remove the secret

# Option 2: Update baseline (if false positive)
make update-baseline

# Option 3: Skip check (emergency only - NOT RECOMMENDED)
git commit --no-verify -m "..."
```

---

## CI/CD Issues

### Problem: GitHub Actions fails but local tests pass

**Possible causes:**

1. **Different Python/Node versions**

   ```yaml
   # Check .github/workflows/*.yml
   python-version-file: '.python-version'  # Single source of truth, matches local
   node-version: '18.x'    # Must match local
   ```

2. **Environment variables missing**

   ```bash
   # Add to GitHub Secrets
   Settings → Secrets → Actions → New repository secret
   ```

3. **Dependencies not cached**

   ```yaml
   # Add caching to workflow
   - uses: actions/cache@v4
     with:
       path: ~/.cache/pip
   ```

### Problem: Docker build fails in CI

**Solution:**

```bash
# Test Docker build locally first
docker compose build api frontend

# Check Docker logs
docker compose logs api

# Verify Dockerfiles
docker build -f api/Dockerfile .
docker build -f frontend/Dockerfile .
```

---

## Clean Slate Solutions

### Nuclear Option 1: Fresh Python Environment

```bash
make clean-all  # Removes .venv
make setup-dev  # Recreates everything
```

### Nuclear Option 2: Fresh Node Environment

```bash
cd frontend
sudo rm -rf node_modules .next package-lock.json
npm install
```

### Nuclear Option 3: Fresh Docker Environment

```bash
docker compose down -v          # Stop and remove volumes
docker system prune -a --volumes  # Remove all Docker data
docker compose up --build       # Rebuild everything
```

### Nuclear Option 4: Complete Reset

```bash
# Clean everything
make clean-all
sudo rm -rf frontend/node_modules frontend/.next
docker compose down -v
docker system prune -a --volumes

# Start fresh
make setup-dev
docker compose up --build
```

---

## Debugging Tips

### Check What's Running

```bash
# Python version
python --version
which python

# Node version
node --version
npm --version

# Virtual environment active?
echo $VIRTUAL_ENV

# Docker containers
docker compose ps

# Processes
ps aux | grep -E "python|node|postgres|ollama"
```

### View Logs

```bash
# Docker logs
docker compose logs -f api
docker compose logs -f frontend
docker compose logs -f postgres

# Pre-commit logs
pre-commit run --all-files --verbose

# npm logs
cat ~/.npm/_logs/*-debug-0.log
```

### Verify Ownership

```bash
# Check who owns files
ls -la frontend/node_modules
ls -la .venv

# Should be your user, not root
whoami  # Your username
```

### Test Individual Components

```bash
# Test Python
.venv/bin/python -c "import fastapi; print('✓ FastAPI works')"

# Test Node
cd frontend && npm run build

# Test Docker
docker compose up api
curl http://localhost:8000/health

# Test Database
docker compose exec postgres psql -U bible -d bibledb -c "SELECT 1;"
```

---

## Production Incidents

### Problem: Browser shows 500 / "Failed to fetch", but the native app and `curl` work fine

**Symptoms:** The website chat fails for browser users (Firefox/Chrome show a CORS or network
error, or the frontend renders a generic "something went wrong" bubble), yet the **Android app keeps
working** and a direct `curl -X POST .../api/v1/chat/stream` returns 200. Health checks and the
`synthetic-chat` monitor stay green.

**Diagnosis:** This is the signature of a **CORS-preflight-only failure**. Browsers send a cross-origin
`OPTIONS` preflight before the real `POST`; native apps and `curl` do not. If only the preflight
breaks, every non-browser client (including all synthetic probes that don't send a preflight) stays
green while every browser is down. Confirm with the exact preflight:

```bash
curl -i -X OPTIONS https://api.voxquieta.org/api/v1/chat/stream \
  -H 'Origin: https://voxquieta.org' \
  -H 'Access-Control-Request-Method: POST' \
  -H 'Access-Control-Request-Headers: content-type,x-turnstile-token'
# Healthy: HTTP 200/204 with Access-Control-Allow-Origin echoing the Origin.
# Broken:  HTTP 500 (or missing Access-Control-Allow-* headers).
```

**Common root cause:** a **FastAPI-vs-OpenTelemetry version skew**. FastAPI ≥ 0.137 / starlette ≥ 1.3
store an `_IncludedRouter` object in `app.routes`; an older `opentelemetry-instrumentation-fastapi`
(pinned transitively by `azure-monitor-opentelemetry`) does `route.path` on it and raises
`'_IncludedRouter' object has no attribute 'path'` on **every preflight** — but only when App Insights
instrumentation is active (production), so it never reproduces in local/CI without
`APPLICATIONINSIGHTS_CONNECTION_STRING` set. Fix: bump `azure-monitor-opentelemetry` to a version whose
instrumentation handles `_IncludedRouter` (see PR #824 / BITB-064). More generally: this class lives in
the OTel/CORS middleware **above** the app, so it emits a `uvicorn` "Exception in ASGI application"
log line rather than the app's `| ERROR |` format, and records no App Insights `requests` row.

**Which alerts catch it:** the `cross-origin-smoke` job in `prod-monitor.yml`, the Azure
`*-preflight-failed` availability alert, and the `*-backend-asgi-exceptions` log alert (all BITB-064 /
BITB-065). If none fired, verify `TF_VAR_ALERT_EMAIL` / `TELEGRAM_CHAT_ID` are set in the deploy env.

> The `*-preflight-failed` alert only fires while the underlying App Insights web test is **Enabled**
> (BITB-224: it was silently off because the provider default is `enabled = false`; BITB-372 retired the
> `*-availability` test and its alert to save ~$29/month, so only the preflight test remains, 1 location every
> 15 minutes). The `webtests-enabled` job in `prod-deploy-drift.yml` pages if the test is
> disabled or missing; re-enable with `terraform apply` or
> `az resource update --ids <id> --set properties.Enabled=true`.

---

### Tracing a single request by its correlation ID

Every API response carries an `X-Request-ID` header. A client-supplied value is kept if it has at most
64 letters, digits, `.`, `_` or `-`; otherwise the `CorrelationIDMiddleware` generates a UUID v4 (BITB-480). Use it to pull every trace of
that one request back out of logs, traces, and the database:

- **Console / Container App logs** — every log line includes the ID in brackets
  (`api/utils/logging_config.py`'s formatter: `... | [%(request_id)s] | <message>`):

  ```bash
  az containerapp logs show \
    --name bible-app-backend --resource-group bible-app-rg --follow \
    | grep '[<request-id>]'
  ```

- **Application Insights `traces`** — the same ID is attached to OTel spans as the `request_id`
  attribute (`scripture/repository.py`), so it's queryable as a `customDimension`:

  ```kusto
  traces
  | where customDimensions.request_id == "<request-id>"
  | order by timestamp asc
  ```

  ```bash
  az monitor app-insights query \
    --app bible-app-insights --resource-group bible-app-rg \
    --analytics-query "traces | where customDimensions.request_id == '<request-id>' | order by timestamp asc"
  ```

- **PostgreSQL** — every query issued during the request is tagged with a
  `/* request_id=<id> */` SQL comment (a `before_cursor_execute` listener in
  `scripture/database.py`), so a slow or stuck query can be matched back to the request via
  `pg_stat_activity` or the server log:

  ```sql
  SELECT pid, state, query_start, query FROM pg_stat_activity
  WHERE query LIKE '%request_id=<request-id>%';
  ```

**Where to get the ID:** it's returned in the response `X-Request-ID` header for every request
(including error responses), so client-side logging/error reporting should capture it alongside any
user-facing error message.

---

### Problem: `ml-safety-path` monitor alert fired (BITB-291)

**Symptoms:** Telegram alert from the `ml-safety-path` job while `content-safety` is green.

**Diagnosis:** read the job log / alert detail.

- `ML safety path down: keyword_fallback decided` - Llama Guard (and the OpenAI Moderation
  failover) are failing; check OpenRouter status/key and `content_safety.fallback_total`.
- `ML safety path down: stage1_keywords` / `default_allow` / `disabled` - the probe message no
  longer reaches ML, or `content_safety_enabled` is off.
- `HTTP 404 ... probe secret mismatch or endpoint not deployed` - repo `MONITOR_PROBE_SECRET`
  differs from the backend's `monitor_probe_secret`, or the backend predates BITB-291.
- `DEGRADED: Llama Guard down, OpenAI Moderation failover decided` only alerts when
  `REQUIRE_PRIMARY=true`; otherwise it is informational (safety still ML-backed).

See `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md` -> Synthetic ML-path probe.

---

## Getting Help

If issues persist:

1. **Check logs**: `docker compose logs <service>`
2. **Verify setup**: `make help` to see all commands
3. **Clean slate**: `make clean-all && make setup-dev`
4. **Check docs**:
   - [PRE_COMMIT_SETUP.md](PRE_COMMIT_SETUP.md)
   - [VIRTUAL_ENV.md](VIRTUAL_ENV.md)
   - [TESTING.md](TESTING.md)

5. **Report issue**: Include:
   - Error message (full output)
   - What you ran: `make setup-dev`
   - OS and versions: `python --version`, `node --version`
   - File ownership: `ls -la frontend/node_modules`
