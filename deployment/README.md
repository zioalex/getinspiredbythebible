<!-- markdownlint-disable MD040 -->
# Azure Terraform Module - Bible Chat Application

Deploy the **Vox Quieta** application on Azure using Container Apps with scale-to-zero capability.

## 💰 Cost

| Service | Actual Configuration |
|---------|---------------------|
| PostgreSQL Flexible | `Standard_B2s` (2 vCore, 4 GB), 64 GB storage (auto-grow ratchet; Terraform declares 32 GB — see BITB-150) |
| Container Registry | Basic (weekly `acr-purge.yml` keeps storage under the included 10 GB, BITB-372) |
| Container Apps | Consumption, `min_replicas = 1` on both (always-on; scale-to-zero NOT in use — cold starts on a chat UI) |
| Log Analytics | PerGB2018, 30-day retention |
| Monitoring | App Insights (workspace-based), 1 CORS-preflight web test (1 location, every 15 min), ~28 alert rules |

Actual spend is measured and tracked by the Phase 0 cost-evidence tooling
(`scripts/collect_cost_evidence.py`, run locally: see `scripts/README_COST_COLLECTION.md`).
The historical estimate table that was here (B1ms, "~$25-40/month") was stale and
removed — see `docs/BACKLOG_STORIES/BITB-150-azure-cost-analysis-monitoring-and-database.md`
and its follow-up stories (BITB-223…234) for the evidence-based analysis and the
accepted optimization levers. `monthly_budget` in `terraform.tfvars` is set from
the measured run rate, not from this README.

### November 2026 meter breakdown (BITB-372)

Cost Management export for `bible-app-rg`, 1-26 Nov 2026: 96.72 CHF (~$116), about $134/month projected
against the $50 budget. Projected to 30 days:

| Line | ~USD/month | Status |
|------|-----------:|--------|
| Postgres B2s compute + 64 GB storage | 57 | Unchanged; DB track BITB-228 -> 230 -> 229 -> 231 |
| App Insights Standard Web Test Execution | 29 | Phase 1: one preflight test, 1 location, every 15 min (~$0.05/day) |
| Log-search alert rules | 15 | Phase 1: all but `rate_limiter_fail_closed` / `backend_asgi_exceptions` evaluate every 15 min instead of 5 |
| Container Apps | 16 | Unchanged |
| Container Registry | 9 | Phase 1: weekly `.github/workflows/acr-purge.yml` (keep every tag newer than 14 days plus the 10 newest older tags per repo, drop the rest and untagged manifests; deployed tags are locked during the run) |
| Log Analytics ingestion | 6.5 | Postgres log volume handled by BITB-233 |

Phase 1 removes about $40/month, so the expected run rate is **~$90-95/month**. That does **not** reach $50:
the remaining gap is the Postgres SKU and storage (BITB-231, gated on BITB-230). Re-export Cost Management
about 7 days after deploying to confirm. The ACR purge needs the `ARM_*` deploy principal to be Contributor
(ACR Tasks run + image lock permissions); run it first with `dry_run=true`. Cadence is guarded by
`api/tests/test_monitoring_alert_cadence.py`.

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Azure Container Apps Environment              │
│  ┌──────────────────┐         ┌──────────────────┐             │
│  │  Frontend        │ ──────▶ │  Backend         │             │
│  │  (Next.js)       │         │  (FastAPI)       │             │
│  │  Port 3000       │         │  Port 8000       │             │
│  └──────────────────┘         └────────┬─────────┘             │
│         │                              │                        │
└─────────┼──────────────────────────────┼────────────────────────┘
          │                              │
          ▼                              ▼
    ┌──────────┐              ┌─────────────────────┐
    │  Users   │              │  PostgreSQL         │
    │  (HTTPS) │              │  + pgvector         │
    └──────────┘              │  (Flexible Server)  │
                              └─────────────────────┘
```

## 📋 Prerequisites

1. **Azure Account** with active subscription
2. **Azure CLI** installed and logged in
3. **Terraform** >= 1.10.0 (earlier versions may fail provider install with `openpgp: key expired`)
4. **Docker** for building images

## 🚀 Quick Start

### 0. Set Up Terraform Remote State (Recommended)

For team collaboration and CI/CD pipelines, use Azure Blob Storage for Terraform state:

```bash
cd deployment

# Run the setup script (creates storage account, resource group, container)
./scripts/setup-tf-backend.sh [subscription_id] [location]

# Example:
./scripts/setup-tf-backend.sh "12345678-1234-1234-1234-123456789012" "northeurope"
```

The script will:

- Create resource group `bible-app-tfstate-rg`
- Create a storage account with versioning enabled
- Create a blob container `tfstate`
- Output the storage account name for use in `terraform init`

**Initialize with remote state:**

```bash
# Option 1: Pass storage account name directly
terraform init -backend-config="storage_account_name=bibleapptfstateXXXXXX"

# Option 2: Use a backend config file (recommended)
cp backend.hcl.example backend.hcl
# Edit backend.hcl with your storage account name
terraform init -backend-config=backend.hcl
```

> **Note:** `backend.hcl` is git-ignored to prevent committing sensitive infrastructure details.

For CI/CD setup, see the [GitHub Actions Workflow](#-cicd-with-github-actions) section.

### 1. Azure CLI Setup

```bash
# Install Azure CLI (if needed)
# macOS: brew install azure-cli
# Windows: winget install Microsoft.AzureCLI
# Linux: curl -sL https://aka.ms/InstallAzureCLIDeb | sudo bash

# Login to Azure
az login

# Set your subscription
az account set --subscription "Your Subscription Name"

# Verify
az account show
```

### 2. Register Required Azure Resource Providers

Azure requires resource providers to be registered before use. Run these commands:

```bash
# Register Container Apps provider
az provider register --namespace Microsoft.App --wait

# Register other required providers
az provider register --namespace Microsoft.ContainerService --wait
az provider register --namespace Microsoft.OperationalInsights --wait
az provider register --namespace Microsoft.CognitiveServices --wait

# Verify registration (should show "Registered")
az provider show --namespace Microsoft.App --query "registrationState" -o tsv
```

**Note:** Registration can take a few minutes. The `--wait` flag will block until complete.

### 3. Clone and Configure

The configuration is split between two files:

- **`terraform.tfvars`** - Non-sensitive configuration (committed to git)
- **`terraform.tfvars.secrets`** - Sensitive credentials (gitignored, local only)

```bash
# Navigate to deployment directory
cd deployment

# The terraform.tfvars file is already committed with default values
# Review and update non-sensitive values as needed
vim terraform.tfvars

# Copy secrets template and fill in your credentials
cp terraform.tfvars.secrets.example terraform.tfvars.secrets
vim terraform.tfvars.secrets
```

### 4. Configuration Files

**`terraform.tfvars`** (committed - non-sensitive values):

```hcl
subscription_id   = "your-subscription-id"
location          = "northeurope"  # or eastus, westus2
resource_suffix   = "mb0172"

# LLM Provider - OpenRouter recommended (broad model choice, ZDR-compatible options)
llm_provider     = "openrouter"
openrouter_model = "meta-llama/llama-3.3-70b-instruct"

# Budget alerts
budget_alert_emails = ["your-email@example.com"]
```

**`terraform.tfvars.secrets`** (gitignored - sensitive values):

```hcl
db_admin_password  = "YourSecurePassword123!"  # pragma: allowlist secret
openrouter_api_key = "sk-or-v1-..."            # pragma: allowlist secret
# claude_api_key   = "sk-ant-..."              # pragma: allowlist secret (if using Claude)
```

**Region Notes:**

- Some Azure regions have restrictions for certain services
- `northeurope` is recommended for European users
- If PostgreSQL fails in your region, set `db_location` to a different region

### 5. Deploy Infrastructure

```bash
# Initialize Terraform
terraform init

# Preview changes (uses both tfvars files)
terraform plan -var-file="terraform.tfvars" -var-file="terraform.tfvars.secrets"

# Deploy (takes ~5-10 minutes)
terraform apply -var-file="terraform.tfvars" -var-file="terraform.tfvars.secrets"
```

> **Note:** Both var-files must be specified. The secrets file overrides/supplements the main config.

### 6. Build and Push Images

#### Option A: Using Docker Compose with .env.production (Recommended)

The `.env.production` file contains all required variables including `ACR_NAME` and `NEXT_PUBLIC_API_URL`.
Create it from the committed template if you don't have it yet: `cp .env.production.example .env.production` (repo root).

```bash
# From the project root (not deployment/)
cd /path/to/getinspiredbythebible

# Login to ACR (source variables from .env.production)
source .env.production
az acr login --name $ACR_NAME

# Build and push using --env-file flag (IMPORTANT: required for build args)
docker compose --env-file .env.production -f docker-compose.prod.yml build --push

# Or build only (without push)
docker compose --env-file .env.production -f docker-compose.prod.yml build

# Push separately
docker compose --env-file .env.production -f docker-compose.prod.yml push
```

**Important:** The `--env-file .env.production` flag is required for docker compose to read
the `NEXT_PUBLIC_API_URL` build argument correctly.

#### Option B: Using Make (Simplified)

```bash
# Build and push all images
make docker-build-prod

# Or build only frontend/backend
make docker-build-prod-frontend
make docker-build-prod-backend
```

#### Option C: Manual Docker Build

```bash
# Source variables
source .env.production

# Login to ACR
az acr login --name $ACR_NAME

# Build backend image
docker build -t ${ACR_NAME}.azurecr.io/bible-backend:latest ./api

# Build frontend image with API URL
docker build -t ${ACR_NAME}.azurecr.io/bible-frontend:latest \
  --target production \
  --build-arg NEXT_PUBLIC_API_URL=${NEXT_PUBLIC_API_URL} \
  ./frontend

# Push images to ACR
docker push ${ACR_NAME}.azurecr.io/bible-backend:latest
docker push ${ACR_NAME}.azurecr.io/bible-frontend:latest
```

#### Verify Image Configuration

After building, verify the correct API URL is baked into the frontend image:

```bash
# Should return NO output (localhost:8000 should NOT be in the image)
docker run --rm ${ACR_NAME}.azurecr.io/bible-frontend:latest \
  sh -c "grep -r 'localhost:8000' .next/ 2>/dev/null | head -3"

# Should return output showing the correct URL
docker run --rm ${ACR_NAME}.azurecr.io/bible-frontend:latest \
  sh -c "grep -r '${NEXT_PUBLIC_API_URL}' .next/ 2>/dev/null | head -3"
```

#### Expected Image Tags

After building, your images should be tagged as:

```
bibleappacrmb0172.azurecr.io/bible-backend:latest
bibleappacrmb0172.azurecr.io/bible-frontend:latest
```

Verify images in ACR:

```bash
az acr repository list --name $ACR_NAME -o table
az acr repository show-tags --name $ACR_NAME --repository bible-backend -o table
az acr repository show-tags --name $ACR_NAME --repository bible-frontend -o table
```

### 7. Update Container Apps

```bash
# Update terraform.tfvars with your images
backend_image  = "bibleappacrmb0172.azurecr.io/bible-backend:latest"
frontend_image = "bibleappacrmb0172.azurecr.io/bible-frontend:latest"

# Re-apply
terraform apply
```

Or update directly via Azure CLI (faster for iterations):

```bash
az containerapp update \
  --name bible-app-backend \
  --resource-group bible-app-rg \
  --image bibleappacrmb0172.azurecr.io/bible-backend:latest

az containerapp update \
  --name bible-app-frontend \
  --resource-group bible-app-rg \
  --image bibleappacrmb0172.azurecr.io/bible-frontend:latest
```

### 8. Load Bible Data and Generate Embeddings

The database needs to be populated with Bible text and vector embeddings for semantic search.

#### Option A: Load from Local Machine (Recommended for First Setup)

```bash
# Navigate to project root
cd /path/to/getinspiredbythebible

# Get Azure database connection details
cd deployment
DB_HOST=$(terraform output -raw postgresql_fqdn)
DB_PASSWORD="your-db-password"  # pragma: allowlist secret

# Set environment variables for scripts
export DATABASE_URL="postgresql://bibleadmin:${DB_PASSWORD}@${DB_HOST}:5432/bibleapp?sslmode=verify-full"

# For Azure OpenAI embeddings (get from Azure Portal)
export AZURE_OPENAI_ENDPOINT="https://your-resource.openai.azure.com/"
export AZURE_OPENAI_API_KEY="your-azure-openai-key"  # pragma: allowlist secret
export AZURE_EMBEDDING_DEPLOYMENT="text-embedding-3-small"

# Install dependencies (if not already)
cd ../scripts
pip install httpx asyncpg sqlalchemy openai

# Step 1: Load Bible translations
python load_bible.py --all  # Loads KJV, Italian, German, etc.

# Step 2: Generate embeddings (takes ~10-15 minutes, costs ~$0.20)
python create_azure_embeddings.py

# Verify data loaded
psql "${DATABASE_URL}" -c "SELECT COUNT(*) FROM verses;"
# Expected: ~100,000+ verses (31K per translation)
```

#### Option B: Test Locally First, Then Push to Azure

```bash
# 1. Test with local Docker setup
make docker-up
cd scripts
DATABASE_URL="postgresql://bible:bible123@localhost:5432/bibledb" python load_bible.py --all  # pragma: allowlist secret

# 2. Once verified, run against Azure DB (replace PASSWORD with your actual password)
export DATABASE_URL="postgresql://bibleadmin:PASSWORD@your-db.postgres.database.azure.com:5432/bibleapp?sslmode=verify-full"  # pragma: allowlist secret
python load_bible.py --all
python create_azure_embeddings.py
```

#### Available Translations

| Code | Language | Name |
|------|----------|------|
| `kjv` | English | King James Version |
| `web` | English | World English Bible |
| `ita1927` | Italian | Riveduta 1927 |
| `deu1912` | German | Luther 1912 |

```bash
# Load specific translation
python load_bible.py --translation kjv

# Load all translations
python load_bible.py --all

# List available translations
python load_bible.py --list

# Re-load only some books of one translation (upsert, BITB-516)
python load_bible.py --translation cuv --books "Revelation,Lamentations"
```

### Finding and repairing chapter gaps (BITB-516)

A chapter with no verse rows makes `/api/v1/scripture/chapter/...` answer 404 and breaks the
topic pages that cite it. Audit a translation, then re-load just the affected books:

```bash
# Source JSON (committed file, --file PATH, or --download from the configured URL)
python scripts/audit_translation_chapters.py --translation cuv --download
# What the database actually holds (needs DATABASE_URL)
DATABASE_URL=... python scripts/audit_translation_chapters.py --translation cuv --db
# Repair, then generate embeddings for the new rows
python scripts/load_bible.py --translation cuv --books "Revelation"
```

`--db --all` audits every configured translation; the production deploy runs it after seeding
and fails on any gap. `load_bible.py` treats a translation as "already loaded" only when it has a verse in every one
of the 1,189 standard chapters, so a re-run repairs a partial load, and a full load that leaves a
chapter empty exits non-zero.

A translation whose versification legitimately has fewer chapters (Schlachter's 3-chapter Malachi)
is listed in `CHAPTER_ALLOWANCES` in `scripts/load_bible.py`; add an entry only after confirming the
source, never to hide a gap.

The audit exits 1 when it finds a gap. If the source is complete but the database is not, re-load;
if a source book is reported as unmapped, fix the name map in `api/utils/translation_registry.py`.

#### Verses without embeddings (BITB-519)

Semantic search cannot find a verse whose embedding is missing, for example right after a re-load.
The same script checks for that in the database:

```bash
DATABASE_URL=... python scripts/audit_translation_chapters.py --embeddings --all
# One translation, tolerating up to 10 unembedded verses (default 0)
DATABASE_URL=... python scripts/audit_translation_chapters.py --embeddings -t cuv --max-missing 10
# Repair: embeds every verse that has none (needs AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY)
DATABASE_URL=... python scripts/create_azure_embeddings.py
```

It exits 1 when a translation has more than `--max-missing` unembedded verses, or no verses at all.
The production deploy runs it after "Generate Embeddings" and fails on a gap. It is skipped when the
deploy is dispatched with `skip_embeddings` or the `AZURE_OPENAI_ENDPOINT` variable is not set.
`load_bible.py --status` is not a substitute: it shows READY from 95% coverage and never fails.

## 🌐 Access Your Application

After deployment, get URLs with:

```bash
terraform output frontend_url
terraform output backend_url
```

## 🔒 Custom Domain with Cloudflare SSL (Optional)

When using Cloudflare as a reverse proxy, you need to configure SSL properly to avoid 525 errors.

### Understanding the SSL Flow

```
User Browser → Cloudflare Edge → Azure Container App
     |              |                    |
     |   HTTPS      |      HTTPS         |
     |   Cloudflare |      Cloudflare    |
     |   SSL Cert   |      Origin Cert   |
```

Azure's default certificate is for `*.azurecontainerapps.io`, not your custom domain.
Cloudflare Origin Certificates solve this by providing a certificate trusted by Cloudflare.

### Step 1: Create Cloudflare Origin Certificate

1. Go to **Cloudflare Dashboard** → Your domain → **SSL/TLS** → **Origin Server**
2. Click **Create Certificate**
3. Select:
   - Private key type: **RSA (2048)**
   - Hostnames: `yourdomain.com`, `*.yourdomain.com`
   - Certificate validity: **15 years** (recommended)
4. Click **Create**
5. Save both files:
   - Certificate → `origin-cert.pem`
   - Private Key → `origin-key.pem`

### Step 2: Convert to PFX Format

Azure Container Apps requires PFX (PKCS#12) format. Use modern AES-256 encryption
(the default in OpenSSL 3.x) — the older RC2/3DES format (OpenSSL 1.x `-legacy`) is
rejected by the Azure CLI version shipped with `azure/login@v3`:

```bash
# Without password (simpler)
openssl pkcs12 -export -out cloudflare-origin.pfx \
  -inkey origin-key.pem \
  -in origin-cert.pem \
  -passout pass:

# Or with password
openssl pkcs12 -export -out cloudflare-origin.pfx \
  -inkey origin-key.pem \
  -in origin-cert.pem \
  -passout pass:yourpassword
```

> **Note:** The CI workflow attempts to auto-normalize legacy PFX files to modern
> format on decode. If the `CLOUDFLARE_ORIGIN_CERT_B64` secret was encoded from an
> OpenSSL 1.x PFX, re-generate it using the commands above and update the secret.

### Step 3: Configure Terraform

Add to your `terraform.tfvars`:

```hcl
# Custom domain configuration
custom_domain_frontend = "voxquieta.org"

# Cloudflare Origin Certificate (path to PFX file)
cloudflare_origin_cert_frontend = "./cloudflare-origin.pfx"
cloudflare_origin_cert_password = ""  # Empty if no password
```

Then apply:

```bash
terraform apply
```

### Step 4: Set Cloudflare SSL Mode

In **Cloudflare Dashboard** → **SSL/TLS** → **Overview**:

- Select **Full (strict)**

This ensures encrypted traffic between Cloudflare and your origin with certificate validation.

### Manual Setup (Without Terraform)

If you prefer to set up manually or need to troubleshoot:

```bash
# 1. Upload certificate to Container App Environment
az containerapp env certificate upload \
  --name bible-app-env \
  --resource-group bible-app-rg \
  --certificate-file cloudflare-origin.pfx \
  --password ""

# 2. List certificates to get the ID
az containerapp env certificate list \
  --name bible-app-env \
  --resource-group bible-app-rg \
  --query "[].{name:name, id:id}" -o table

# 3. Add hostname (if not already added)
az containerapp hostname add \
  --name bible-app-frontend \
  --resource-group bible-app-rg \
  --hostname voxquieta.org

# 4. Bind certificate to hostname
az containerapp hostname bind \
  --name bible-app-frontend \
  --resource-group bible-app-rg \
  --hostname voxquieta.org \
  --certificate <certificate-name-or-id> \
  --environment bible-app-env

# 5. Verify
curl -I https://voxquieta.org
```

### Troubleshooting SSL Issues

| Error | Cause | Solution |
|-------|-------|----------|
| 525 SSL Handshake Failed | Certificate mismatch | Install Cloudflare Origin Certificate |
| 526 Invalid SSL Certificate | Origin cert not trusted | Use "Full" mode (not strict) or fix cert |
| 521 Web Server Down | Container not running | Check container app status |

```bash
# Check if certificate is bound
az containerapp hostname list \
  --name bible-app-frontend \
  --resource-group bible-app-rg

# Check container logs
az containerapp logs show \
  --name bible-app-frontend \
  --resource-group bible-app-rg \
  --follow
```

### Rotating `CLOUDFLARE_ORIGIN_CERT_B64`

When the deploy workflow fails at the **Decode Cloudflare Origin Certificate**
step with `CLOUDFLARE_ORIGIN_CERT_B64 is set but the resulting PFX cannot be
read`, the GitHub Actions secret holds an unreadable PFX (corrupted upload,
wrong password, or a legacy-format PFX the auto-normalizer in CI couldn't
convert). Rebuild the secret from the original Cloudflare Origin Cert files:

```bash
# 0. Make sure you still have origin-cert.pem and origin-key.pem from
#    "Step 1: Create Cloudflare Origin Certificate" above. If not, create a
#    new origin cert in Cloudflare Dashboard (it can coexist with the old
#    one — Cloudflare allows multiple active origin certs per zone) and use
#    those new files here.

# 1. Re-export the cert as a modern (AES-256) PFX. The password must match
#    TF_VAR_cloudflare_origin_cert_password (use an empty pass for no
#    password). OpenSSL 3.x produces a modern PFX by default.
openssl pkcs12 -export -out cloudflare-origin.pfx \
  -inkey origin-key.pem -in origin-cert.pem \
  -passout "pass:$TF_VAR_cloudflare_origin_cert_password"

# 2. Verify the PFX is readable with the same password CI will use.
openssl pkcs12 -in cloudflare-origin.pfx \
  -passin "pass:$TF_VAR_cloudflare_origin_cert_password" -noout

# 3. Base64-encode (single line, no wrap) and refresh the GitHub Actions
#    secret. Requires `gh auth login` and repo write permissions.
base64 -w0 cloudflare-origin.pfx | gh secret set CLOUDFLARE_ORIGIN_CERT_B64

# 4. (Optional) If the cert password changed, also update:
#      gh secret set TF_VAR_CLOUDFLARE_ORIGIN_CERT_PASSWORD
```

Re-run the failed deploy. The workflow's bind step will pick up the new cert
from the Container App Environment automatically — its trigger hashes
`cloudflare-origin.pfx`, so a refreshed secret triggers re-binding even if
the underlying cert (SANs, expiry) is unchanged.

**Why the workflow now fails hard instead of warning.** Earlier versions of
the workflow logged a warning on this condition and skipped the cert upload
& bind, so production deploys silently shipped without an SSL binding for
custom domains, surfacing as HTTP 525 from Cloudflare. Hard-failing the
deploy/destroy jobs makes the regression visible. The plan-only (`tf-plan`)
job still warns and skips so it doesn't block PR review when the secret is
broken.

## 📁 Project Structure

```
deployment/
├── main.tf                        # Main infrastructure
├── backend.tf                     # Remote state configuration
├── variables.tf                   # Input variables
├── outputs.tf                     # Output values
├── terraform.tfvars               # Non-sensitive config (COMMITTED)
├── terraform.tfvars.secrets       # Secrets (GITIGNORED, local only)
├── terraform.tfvars.secrets.example # Template for secrets
├── terraform.tfvars.example       # Full example for reference
├── backend.hcl.example            # Example backend config
├── scripts/
│   ├── setup-tf-backend.sh        # Setup Azure storage for state
│   └── setup-github-spn.sh        # Setup Service Principal for CI/CD
├── .gitignore                     # Ignore secrets
└── README.md                      # This file
```

**Configuration Split:**

| File | Contains | Git Status |
|------|----------|------------|
| `terraform.tfvars` | Non-sensitive config (regions, sizes, models) | Committed |
| `terraform.tfvars.secrets` | Passwords, API keys | Gitignored |
| GitHub Secrets | CI/CD secrets only | N/A |

## 🔧 Configuration Options

### Scale-to-Zero (Cost Savings)

```hcl
# Containers scale to 0 when not in use
backend_min_replicas  = 0  # Scale to zero
backend_max_replicas  = 2  # Handle traffic spikesged

frontend_min_replicas = 0
frontend_max_replicas = 2
```

**Trade-off:** First request after idle takes ~2-5 seconds (cold start).

### Always-On (No Cold Starts)

```hcl
# Keep at least 1 replica running
backend_min_replicas  = 1  # ~$15-20 more/month
frontend_min_replicas = 1
```

### Resource Sizing

```hcl
# Larger containers for better performance
backend_cpu    = 1.0    # More CPU for embeddings
backend_memory = "2Gi"  # More memory for vector operations
```

### PostgreSQL server logs (BITB-233)

- **No diagnostic setting:** PostgreSQL server logs are not shipped anywhere
  (no `azurerm_monitor_diagnostic_setting` for the server), so they stay on the
  server's local disk and cost nothing in Log Analytics.
- `log_connections` and `log_checkpoints` are **off** (noise on a pooled,
  read-dominated app).
- `log_min_duration_statement` is kept at **100 ms** for slow-query diagnosis.
- **Warning:** do not add a PostgreSQL diagnostic setting by hand in the portal.
  That creates Terraform-invisible ingestion that `prod-deploy-drift.yml` does
  not watch. If query logs are wanted, codify the setting in Terraform with a
  cost estimate first (see BITB-233 Option B).

## 🔄 CI/CD with GitHub Actions

### Terraform Infrastructure Pipeline

The repository includes a GitHub Actions workflow (`.github/workflows/azure-deploy.yml`) that automates infrastructure management:

| Trigger | Action |
|---------|--------|
| Pull Request | Plan only (shows what would change) |
| Push to main | Plan + Apply (with approval) |
| Manual dispatch | Plan, Apply, or Destroy |

Plan, apply and destroy pass `-lock-timeout=10m`, so a run that meets a concurrent run holding the Terraform state lease waits up to 10 minutes instead of failing immediately (BITB-330).

**Configuration in CI/CD:**

The workflow uses a split configuration approach:

- **`terraform.tfvars`** (committed) - Non-sensitive config is read from the repo
- **GitHub Secrets** - Only actual secrets are stored as repository secrets

**Required GitHub Secrets:**

| Secret | Description |
|--------|-------------|
| `ARM_CLIENT_ID` | Azure Service Principal Client ID |
| `ARM_CLIENT_SECRET` | Azure Service Principal Client Secret |
| `ARM_SUBSCRIPTION_ID` | Azure Subscription ID |
| `ARM_TENANT_ID` | Azure Tenant ID |
| `TF_STORAGE_ACCOUNT` | Storage account name for Terraform state |
| `TF_VAR_DB_ADMIN_PASSWORD` | Database admin password |
| `TF_VAR_DB_APP_PASSWORD` | Password of the app's own database login (optional, [see below](#least-privilege-database-login-for-the-app-bitb-481)). Must be a **repository** secret, not an environment secret |
| `TF_VAR_OPENROUTER_API_KEY` | OpenRouter API key |
| `TF_VAR_CLAUDE_API_KEY` | Claude API key (optional, if using Claude) |
| `CLOUDFLARE_ORIGIN_CERT_B64` | Base64-encoded Cloudflare Origin Certificate (optional) |
| `TF_VAR_CLOUDFLARE_ORIGIN_CERT_PASSWORD` | Certificate password (optional) |

**Create a Service Principal for GitHub Actions:**

Use the automated setup script to create the SPN for your environment:

```bash
cd deployment/scripts

# For development environment
./setup-github-spn.sh -e dev

# For non-production/staging
./setup-github-spn.sh -e np

# For production (recommended: also set secrets automatically)
./setup-github-spn.sh -e prod -r ${GITHUB_REPO} -g

# With specific subscription
./setup-github-spn.sh -e prod -s "${ARM_SUBSCRIPTION_ID}" -r ${GITHUB_REPO}
```

The script will:

- Create a service principal named `github-actions-bible-app-{env}`
- Assign the Contributor role to your subscription
- Grant `User Access Administrator` on the Log Analytics workspace (see below)
- Output the secrets you need to add to GitHub
- Optionally set GitHub secrets directly (requires `gh` CLI)

**Why the deploy SP needs more than Contributor:**

Azure's built-in `Contributor` role deliberately excludes
`Microsoft.Authorization/roleAssignments/write` (it's excluded from every built-in
role except Owner and User Access Administrator, to prevent privilege escalation).
Terraform's `azurerm_role_assignment` resources — e.g.
`telegram_logic_app_logs_reader` in `monitoring.tf`, which lets the Telegram
Logic App's managed identity read Log Analytics query results — need that
permission to apply. `Contributor` alone is not enough and `terraform apply` will
fail with `AuthorizationFailed` on any such resource.

To keep the deploy SP's extra privilege narrow, `setup-github-spn.sh` grants it
`User Access Administrator` scoped to just the Log Analytics workspace resource,
not the subscription or resource group. It does this every time it runs against
an SPN that already exists — whether or not you choose to reset that SPN's
credentials — so re-running the script against an SP that predates this grant
picks it up without rotating secrets. On a **brand-new** environment the
workspace won't exist yet on first run (it's created by the first
`terraform apply`), so the script prints a one-time follow-up `az role assignment
create` command to run after that first apply completes.

If you add a new `azurerm_role_assignment` resource on a *different* Azure
resource, it needs its own such grant on that resource's scope, or the deploy
will fail the same way.

**Environment Protection:**

Create a GitHub environment named `production` with required reviewers for apply/destroy operations:

1. Go to your repo → Settings → Environments
2. Create environment: `production`
3. Add required reviewers (people who must approve deployments)
4. Optionally restrict deployments to the `main` branch only

### Application Deployment Pipeline

Create `.github/workflows/deploy.yml` for container deployments:

```yaml
name: Deploy to Azure

on:
  push:
    branches: [main]

env:
  ACR_NAME: bibleappacr123abc  # Your ACR name

jobs:
  build-and-deploy:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - uses: azure/login@v3
        with:
          creds: ${{ secrets.AZURE_CREDENTIALS }}

      - name: Build and push backend
        run: |
          az acr login --name $ACR_NAME
          docker build -t $ACR_NAME.azurecr.io/bible-backend:${{ github.sha }} ./backend
          docker push $ACR_NAME.azurecr.io/bible-backend:${{ github.sha }}

      - name: Deploy backend
        run: |
          az containerapp update \
            --name bible-app-backend \
            --resource-group bible-app-rg \
            --image $ACR_NAME.azurecr.io/bible-backend:${{ github.sha }}
```

## 🛠️ Useful Commands

```bash
# View container logs
az containerapp logs show \
  --name bible-app-backend \
  --resource-group bible-app-rg \
  --follow

# Check container status
az containerapp show \
  --name bible-app-backend \
  --resource-group bible-app-rg \
  --query "properties.runningStatus"

# Scale manually
az containerapp update \
  --name bible-app-backend \
  --resource-group bible-app-rg \
  --min-replicas 1 \
  --max-replicas 5

# View costs
az consumption usage list \
  --start-date 2024-01-01 \
  --end-date 2024-01-31
```

## 🔐 Security Best Practices

### Built-in Security Features (Enabled by Default)

The application includes several security features that are enabled by default in production:

| Feature | Variable | Default | Description |
|---------|----------|---------|-------------|
| Rate Limiting | `rate_limit_enabled` | `true` | Limits requests per IP/session |
| Content Filtering | `content_filter_enabled` | `true` | Blocks profanity, spam, URLs |
| Debug Mode | `debug_mode` | `false` | Prevents verbose error messages |
| Message Length | `max_message_length` | `500` | Prevents oversized messages |

### Configuration in Terraform

```hcl
# Security settings (in terraform.tfvars)
debug_mode                     = false  # MUST be false in production
log_level                      = "INFO"
rate_limit_enabled             = true
rate_limit_requests_per_minute = 20
rate_limit_open_paid_per_minute = 60 # search + chat finalize, all callers together
content_filter_enabled         = true
max_message_length             = 500
```

### Additional Best Practices

1. **Restrict Database Access**

   ```hcl
   client_ip = "YOUR.IP.ADDRESS"  # Only allow your IP
   ```

2. **Use Managed Identity** (advanced)
   - Remove ACR admin credentials
   - Use system-assigned identity

3. **Enable HTTPS Only**
   - Already configured in Container Apps

4. **Rotate Secrets Regularly**

   ```bash
   az containerapp secret set \
     --name bible-app-backend \
     --resource-group bible-app-rg \
     --secrets claude-api-key=NEW_KEY
   ```

5. **Monitor Security Violations**
   - Check logs for rate limit and content filter violations
   - Review Azure Log Analytics for suspicious patterns

## Least-privilege database login for the app (BITB-481)

With `TF_VAR_DB_APP_PASSWORD` unset, the backend connects as the Postgres administrator. With it
set, `DATABASE_URL` uses `voxquieta_app`, which can read scripture and write only feedback,
contact, telemetry, session and rate-limit rows (see
[`docs/SECURITY.md`](../docs/SECURITY.md#database-logins)). Migrations, seeding and backups keep
using the administrator.

The secret must be a **repository** secret. The `tf-plan` job on `main` runs outside the
`production` environment, so an environment secret would be missing from the plan and the app
would silently stay on the administrator.

### Switch it on

1. Deploy the release that contains Alembic revision `r0014` (the deploy runs migrations). It
   creates the role **without** a password.
2. Generate a password of at least 16 characters (`openssl rand -hex 24`) and set it on the role,
   connected as the administrator. `\password` keeps it out of the shell history and server logs:

   ```bash
   psql "host=<server-fqdn> port=5432 dbname=<db> user=<admin> sslmode=verify-full sslrootcert=system"
   \password voxquieta_app
   ```

3. **Verify the login before setting the secret** (a wrong password would take the app down):

   ```bash
   psql "host=<server-fqdn> port=5432 dbname=<db> user=voxquieta_app sslmode=verify-full sslrootcert=system" \
     -c "SELECT current_user, count(*) FROM books;"
   ```

4. Store it and redeploy without rebuilding the images:

   ```bash
   gh secret set TF_VAR_DB_APP_PASSWORD        # paste the same password
   gh workflow run azure-deploy.yml -f action=deploy -f skip_build=true
   ```

5. Confirm chat, search and feedback work in production, and that the backend logs show no
   `permission denied`.

A database rebuilt on a **new** server has the role without a password. If the secret is already
set, set the password on the role (or delete the secret) before starting the app.

A local `terraform apply` needs `db_app_password` in `terraform.tfvars.secrets` as well, or it
switches the app back to the administrator.

### Rotate the password

The running app keeps its open connections, but every new one needs the new password, so do this
at a quiet time and run the steps back to back: `\password voxquieta_app`, verify the login,
`gh secret set TF_VAR_DB_APP_PASSWORD`, then dispatch the deploy as above. To avoid that window
altogether, roll back first (below), change the password, and switch it on again.

### Roll back

Delete the secret and redeploy; the app returns to the administrator login:

```bash
gh secret delete TF_VAR_DB_APP_PASSWORD
gh workflow run azure-deploy.yml -f action=deploy -f skip_build=true
```

Do not use `alembic downgrade` for this, and never downgrade past `r0014` while the app connects
as `voxquieta_app`: that removes its grants and drops the role.

## 🔍 Synthetic Monitor Probe Secrets

Two independent shared secrets let an automated probe send the `X-Monitor-Probe-Secret` header to
bypass Turnstile and rate limits (`api/utils/monitor_probe.py`), so probes exercise the real request
path without needing to solve a CAPTCHA. Everything else (content filter, validation, application
logic) still applies. Bypass is fail-closed: if a secret is unset, the matching header is ignored.

| Secret | Used by | Why it's separate |
|--------|---------|--------------------|
| `MONITOR_PROBE_SECRET` | Server-to-server GitHub Actions probes: `prod-monitor.yml` (health/chat/search/cross-origin-smoke jobs) and `weekly-report.yml` | Never leaves GitHub-hosted runners |
| `SMOKE_PROBE_SECRET` | The production **browser** smoke test: `prod-browser-smoke.yml` → `frontend/e2e/prod-chat-smoke.spec.ts` | Transits an ephemeral CI Chromium session (injected via Playwright `addInitScript`, never shipped in the deployed frontend bundle — verify with `grep` on a build if in doubt), so it's kept independently rotatable from the server-to-server secret |

### Setup Steps

1. **Generate a value** for each secret you want to enable (either can be set independently; skip
   the ones you don't need). Any high-entropy random string works — this is a bearer-style shared
   secret, not a signing key:

   ```bash
   openssl rand -hex 32
   ```

2. **Set as GitHub repo secrets** (Settings → Secrets and variables → Actions → New repository
   secret, or via the CLI):

   ```bash
   openssl rand -hex 32 | gh secret set MONITOR_PROBE_SECRET
   openssl rand -hex 32 | gh secret set SMOKE_PROBE_SECRET
   ```

3. **Redeploy** (or re-run `azure-deploy.yml`). Both secrets are already wired end-to-end — repo
   secret → `TF_VAR_monitor_probe_secret` / `TF_VAR_smoke_probe_secret` (`azure-deploy.yml`) →
   Terraform variable (`deployment/variables.tf`) → Container App secret (`deployment/main.tf`) →
   `settings.monitor_probe_secret` / `settings.smoke_probe_secret` (`api/config.py`). No manual Azure
   Key Vault step is needed (unlike the Telegram bot token).

### OpenAI Moderation key (`OPENAI_API_KEY`, BITB-288)

Not a probe secret, but provisioned the same out-of-band way (so rotating it never replaces the
backend app): repo secret `OPENAI_API_KEY` -> `TF_VAR_openai_api_key` (`azure-deploy.yml`) ->
`openai_api_key` (`deployment/variables.tf`, gates the `openai-api-key` ACA secret + `OPENAI_API_KEY`
env `secretRef`) -> real value set by the *Populate out-of-band secrets in backend Container App*
step. Optional: unset = content-safety OpenAI Moderation failover disabled. It sends user message
text to OpenAI's Moderation endpoint, so confirm OpenAI data retention is acceptable first. Setup
and verification: `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md` -> *Production wiring*.

### OpenAI Moderation per-category thresholds (`openai_moderation_category_thresholds`, BITB-394)

A JSON string wired into the backend as `OPENAI_MODERATION_CATEGORY_THRESHOLDS`. Default
`{"violence": 0.6, "violence/graphic": 0.6}` (Bible questions about violent passages stay allowed;
other categories keep 0.5). It must be valid JSON (Terraform validation); the app rejects unknown
categories at startup. Override it in `terraform.tfvars` (see the commented example).

### Azure AI Content Safety (`enable_azure_content_safety`, BITB-294)

Optional, off by default (`enable_azure_content_safety = false` in `terraform.tfvars`). When true,
Terraform creates an `azurerm_cognitive_account` (kind `ContentSafety`, SKU `azure_content_safety_sku`
= `F0` or `S0`, region `azure_content_safety_location` or `location`) and wires
`AZURE_CONTENT_SAFETY_*` plus `CONTENT_SAFETY_ML_FAILOVER_CHAIN=openai_moderation,azure` into the
backend. No GitHub secret is needed: `azure-deploy.yml` pre-seeds a placeholder ACA secret named
`azure-content-safety-key` before apply and sets the real key (from the `azure_content_safety_key` terraform output) after
apply, in the *Populate out-of-band secrets* step. It sends user message text to Azure, so the privacy
policy must disclose it first (BITB-353). Keep `content_safety_mode = "ml_only"`: in `hybrid` mode Azure
screens every message (not just failovers), which would exhaust the F0 quota. Details: `docs/HOW-TO-ENABLE-CONTENT-SAFETY.md`.

### Verifying Setup

```bash
# Server-to-server bypass (MONITOR_PROBE_SECRET)
curl -X POST "https://<backend>/api/v1/chat/stream" \
  -H "Content-Type: application/json" \
  -H "X-Monitor-Probe-Secret: $MONITOR_PROBE_SECRET" \
  -d '{"message":"What does John 3:16 say?","conversation_history":[],"include_search":true}'
```

For `SMOKE_PROBE_SECRET`, trigger **Actions → Prod Browser Smoke → Run workflow** — once the secret
is set, the Chromium test actually runs (rather than skipping) and should report a streamed assistant
reply.

### Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| `prod-chat-smoke.spec.ts` reports 0 tests run (skipped) | `SMOKE_PROBE_SECRET` repo secret not set | Set it (Setup Steps above); the job itself still reports success while skipped |
| 403 from Turnstile even with the header set | Secret mismatch, or the repo secret was set but the backend hasn't been redeployed yet | Confirm the value matches `settings.monitor_probe_secret` / `settings.smoke_probe_secret` in the deployed environment; redeploy |
| `prod-monitor.yml` probes suddenly start failing with 403 | `MONITOR_PROBE_SECRET` rotated in GitHub but not redeployed (or vice versa) | Keep the repo secret and the deployed backend in sync; redeploy after rotating |

## 📧 Email Notifications (SMTP2GO)

The application can send email notifications for contact form submissions and negative feedback.
This uses [SMTP2GO](https://www.smtp2go.com/)'s HTTP API.

### Setup Steps

1. **Create SMTP2GO Account**
   - Sign up at [smtp2go.com](https://www.smtp2go.com/) (free tier: 1,000 emails/month)
   - Verify your sender domain or email address

2. **Get API Key**
   - Go to Settings → API Keys in SMTP2GO dashboard
   - Create a new API key with "Email sending" permission
   - Copy the key (starts with `api-`)

3. **Configure Environment Variables**

   Add to your `terraform.tfvars`:

   ```hcl
   # Email notifications
   smtp2go_enabled      = true
   smtp2go_api_key      = "api-xxxxxxxxxxxxxxxx"  # pragma: allowlist secret
   smtp2go_sender_email = "noreply@yourdomain.com"
   smtp2go_sender_name  = "Vox Quieta"
   contact_notification_email = "your-email@example.com"
   ```

   Or set as Container App secrets:

   ```bash
   az containerapp secret set \
     --name bible-app-backend \
     --resource-group bible-app-rg \
     --secrets smtp2go-api-key=api-xxxxxxxxxxxxxxxx

   az containerapp update \
     --name bible-app-backend \
     --resource-group bible-app-rg \
     --set-env-vars \
       SMTP2GO_ENABLED=true \
       SMTP2GO_API_KEY=secretref:smtp2go-api-key \
       SMTP2GO_SENDER_EMAIL=noreply@yourdomain.com \
       CONTACT_NOTIFICATION_EMAIL=your-email@example.com
   ```

### What Gets Notified

| Event | Email Sent To | Content |
|-------|---------------|---------|
| Contact form submission | `CONTACT_NOTIFICATION_EMAIL` | Subject type, message, user's reply email |
| Negative feedback (thumbs down) | `CONTACT_NOTIFICATION_EMAIL` | User comment, original question, AI response |

### Verifying Setup

1. Submit a test contact form on the website
2. Check your notification email inbox
3. Check SMTP2GO dashboard for delivery status

### Troubleshooting Email Issues

```bash
# Check backend logs for email errors
az containerapp logs show \
  --name bible-app-backend \
  --resource-group bible-app-rg \
  --filter "email"

# Common issues:
# - "SMTP2GO API key not configured" → Set SMTP2GO_API_KEY
# - "Email disabled" → Set SMTP2GO_ENABLED=true
# - API returns failure → Check SMTP2GO dashboard for errors
```

## 🐛 Troubleshooting

### Container Won't Start

```bash
# Check logs
az containerapp logs show -n bible-app-backend -g bible-app-rg

# Check events
az containerapp revision list -n bible-app-backend -g bible-app-rg -o table
```

### Database Connection Issues

```bash
# Verify firewall rules
az postgres flexible-server firewall-rule list \
  --resource-group bible-app-rg \
  --server-name bible-app-db-xxx

# Test connection
psql "host=bible-app-db-xxx.postgres.database.azure.com dbname=bibleapp user=bibleadmin sslmode=verify-full"
```

Rules named `gha-<epoch>-...` are temporary (BITB-468): a deploy job that cannot reach the server
adds one for its runner's address (`scripts/ci_db_firewall.sh`) and removes it when it ends. The
daily `db-firewall-cleanup.yml` sweep deletes any older than 6 hours (left by a killed job). To
remove one by hand: `make az-pg-remove-ip RULE=<rule-name>` (`make az-pg-list-rules` lists them).

### Cold Start Too Slow

Set `min_replicas = 1` to keep containers warm (costs ~$15-20 more/month).

## 🗑️ Cleanup

```bash
# Destroy all resources
terraform destroy

# Or delete resource group directly
az group delete --name bible-app-rg --yes
```

## 📊 Monitoring

View your spending in Azure Portal:

1. Go to **Cost Management + Billing**
2. Select **Cost analysis**
3. Filter by resource group: `bible-app-rg`

Budget alerts will email you at 80% and 100% of your $50 limit.

### PostgreSQL storage auto-grow guards (BITB-232)

`auto_grow_enabled` stays on, but each auto-grow is a permanent cost step (Azure cannot
shrink the disk; see BITB-229). Two guards watch it:

- **Pre-grow warning:** `db_storage_pregrow` in `monitoring.tf` (sev3, `storage_percent`
  >70% averaged over 15 min, same action group as `db_storage`). Tuned above the observed
  p95 (63.6%). Investigate what is writing before the disk doubles.
- **Post-grow tripwire:** the `db-storage-size` job in `.github/workflows/prod-deploy-drift.yml`
  (every 15 min) runs `scripts/monitor/check_db_storage_size.py`, which compares the
  provisioned `storageSizeGb` of every server in the resource group to
  `EXPECTED_DB_STORAGE_GB` and pages Telegram on any mismatch (or if it cannot verify).
  Utilization drops after a grow, so only this check sees the event itself.
  A grow cannot be undone, so the mismatch persists: expect a re-page about every 30 min
  (the notify action's repeat cadence) until a PR updates `EXPECTED_DB_STORAGE_GB`. That
  is deliberate — it forces the baseline to be acknowledged in code. It is not a 3am
  action: acknowledge it the next morning.

**Expected size is 64 GB, not the declared 32 GB.** `main.tf` declares `storage_mb = 32768`
(with `ignore_changes`), but the live disk already ratcheted to 64 GB. The workflow's
`EXPECTED_DB_STORAGE_GB` is therefore `64`; lower it to `32` when BITB-229's dump/restore
shrinks the disk, and update it after any deliberate resize. Needs the same `ARM_*` and
`TELEGRAM_*` secrets as the other drift jobs. Test-fire via Actions -> Prod Deploy Drift
-> `force_alert=true`.

## 🔗 Resources

- [Azure Container Apps Documentation](https://learn.microsoft.com/en-us/azure/container-apps/)
- [PostgreSQL Flexible Server](https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/)
- [pgvector on Azure](https://learn.microsoft.com/en-us/azure/postgresql/flexible-server/how-to-use-pgvector)
- [Terraform AzureRM Provider](https://registry.terraform.io/providers/hashicorp/azurerm/latest)

## Cloudflare Manual Configuration Checklist

Some Cloudflare settings cannot be managed by Terraform and must be
configured manually in the Cloudflare Dashboard. After deploying a new
domain or changing certificates, verify all of these:

### Turnstile Hostname Allow-List

The Cloudflare Turnstile widget will silently fail if the hostname it
runs on is not in the allow-list. When adding a new domain:

1. Go to **Cloudflare Dashboard** -> **Turnstile** -> select your widget
2. Under **Hostname Management**, add every domain the frontend runs on (e.g. `voxquieta.org`, `www.voxquieta.org`)
3. The Turnstile site key in `terraform.tfvars` (`turnstile_site_key`) must match the widget

**Symptom if missing:** Backend logs show "Missing Turnstile token"
for all requests. Frontend silently falls back to sending requests
without a token.

### SSL/TLS Mode

1. Go to **SSL/TLS** -> **Overview**
2. Set mode to **Full (Strict)** when using Cloudflare Origin Certificates
3. "Full (Strict)" validates the origin cert is trusted by Cloudflare; "Full" skips validation

**Symptom if wrong:** Error 526 (Invalid SSL Certificate) when set to "Full (Strict)" without a valid origin cert installed.

### IP Geolocation (crisis card, BITB-255)

The API reads Cloudflare's `CF-IPCountry` header to show the emergency and crisis numbers
of the country the user is actually in (see `docs/HOW-TO-VERIFY-CRISIS-RESOURCES.md`).
Cloudflare only adds that header when the setting is on:

1. Go to **Cloudflare Dashboard** -> your domain -> **Network**
2. Set **IP Geolocation** to **On** (free on every plan; no geo-IP database, nothing is stored)
3. The proxied record that serves `api.voxquieta.org` must be **Proxied** (orange cloud)

**Symptom if missing:** the crisis card still appears, but it falls back to the client's
locale region, then the language default (for Arabic: international link only), so a traveller
or VPN user may be shown the wrong country's numbers until they pick theirs in the card.
`XX` (unknown) and `T1` (Tor) are ignored by the API.

### Origin Certificate Creation

When creating a new Cloudflare Origin Certificate:

1. Go to **SSL/TLS** -> **Origin Server** -> **Create Certificate**
2. Select RSA (2048), add hostnames: `yourdomain.com`, `*.yourdomain.com`
3. Set validity to 15 years
4. Save cert as `origin-cert.pem` and key as `origin-key.pem`
5. Convert to PFX (modern AES format — do **not** use `-legacy`):
   `openssl pkcs12 -export -out cloudflare-origin.pfx -inkey origin-key.pem -in origin-cert.pem -passout pass:`
6. Base64-encode for CI: `base64 -w 0 cloudflare-origin.pfx` and store as `CLOUDFLARE_ORIGIN_CERT_B64` GitHub secret

**Important:** A wildcard cert (`*.voxquieta.org`) does NOT cover
the apex domain (`voxquieta.org`). Ensure both are listed as
hostnames when creating the cert.

### DNS Records

For each custom domain, create:

| Type | Name | Target | Proxy |
|------|------|--------|-------|
| CNAME | `@` (or subdomain) | `<app>.agreeablesea-6ee07535.northeurope.azurecontainerapps.io` | Proxied |
| TXT | `asuid.<domain>` | `<domain_verification_id>` (from `terraform output`) | DNS only |

### Domain Verification ID

Get the verification ID needed for the TXT record:

```bash
terraform output domain_verification_id
```

## Rollback: Emergency Cert Rebind

If a deployment breaks custom domain HTTPS (Cloudflare **525** SSL Handshake Failed or **526**
Invalid SSL certificate), use these commands to manually fix without waiting for a full CI/CD cycle.

**Most common cause:** a Terraform apply **replaced** a Container App (e.g. `backend_secret_trigger`
fires when a probe/API secret is rotated). The recreated app loses its imperatively-bound custom
domain + certificate. Since the 2026-07-07 incident the rebind provisioners also key on
`terraform_data.backend_secret_trigger.id`, so the *same apply* re-binds automatically — this manual
runbook remains for older states and any other path that drops the binding.

```bash
# Variables — adjust for your environment
ENV_NAME="bible-app-env"
RG="bible-app-rg"
FRONTEND_APP="bible-app-frontend"
BACKEND_APP="bible-app-backend"

# 0. If the app was REPLACED, the hostname itself is gone too — re-add it first
#    (idempotent; errors harmlessly if already attached)
az containerapp hostname add --name $BACKEND_APP --resource-group $RG \
  --hostname api.voxquieta.org || true

# 1. Upload the certificate (if not already present)
az containerapp env certificate upload \
  --name $ENV_NAME \
  --resource-group $RG \
  --certificate-file cloudflare-origin.pfx \
  --password ""

# 2. Find the correct certificate by SAN
az containerapp env certificate list \
  --name $ENV_NAME \
  --resource-group $RG \
  --query "[].{name:name, SANs:properties.subjectAlternativeNames, expiry:properties.expirationDate}" \
  -o table

# 3. Get cert ID for voxquieta.org
CERT_ID=$(az containerapp env certificate list \
  --name $ENV_NAME \
  --resource-group $RG \
  --query "[?properties.subjectAlternativeNames[?contains(@, 'voxquieta.org')]] | [0].id" \
  -o tsv)
echo "Using cert: $CERT_ID"

# 4. Bind to frontend
az containerapp hostname bind \
  --name $FRONTEND_APP \
  --resource-group $RG \
  --hostname voxquieta.org \
  --certificate "$CERT_ID" \
  --environment $ENV_NAME

# 5. Bind to backend
az containerapp hostname bind \
  --name $BACKEND_APP \
  --resource-group $RG \
  --hostname api.voxquieta.org \
  --certificate "$CERT_ID" \
  --environment $ENV_NAME

# 6. Verify through Cloudflare edge
curl -sI https://voxquieta.org/health | grep -E 'HTTP|cf-ray'
curl -sI https://api.voxquieta.org/health | grep -E 'HTTP|cf-ray'
```

## Rollback: Broken Backend/Frontend Revision

Both Container Apps run `revision_mode = "Single"` — there is no traffic-split/revert between
revisions, so a bad deploy fully replaces the serving image immediately (see the
2026-07-21 `api/reports/` `.dockerignore` incident, where the deployed backend
crash-looped on `ModuleNotFoundError: No module named 'reports'`). The fastest fix is to
push a previously-good image straight to the Container App with `az containerapp update`,
which bypasses the full CI/Terraform cycle. Follow up with a real fix-forward PR — this is
a break-glass step, not a substitute for one.

```bash
RG="bible-app-rg"
ACR="bibleappacrmb0172"
APP="bible-app-backend"     # or bible-app-frontend

# 1. Confirm it's actually crash-looping (ProvisioningState/RunningState, restart count)
az containerapp revision list -n $APP -g $RG -o table
az containerapp logs show -n $APP -g $RG --tail 50

# 2. Find the last known-good image tag. Tags are the deploying commit SHA
#    (see .github/workflows/azure-deploy.yml "Extract metadata" step) — pick the SHA
#    from the last commit before the one that broke it (`git log --oneline -- api/`),
#    or list what's actually in ACR ordered by push time:
az acr repository show-tags -n $ACR --repository bible-backend \
  --orderby time_desc --top 10 -o table

# 3. Point the Container App straight at that image (creates + activates a new
#    revision immediately; no terraform apply needed)
az containerapp update \
  --name $APP \
  --resource-group $RG \
  --image "$ACR.azurecr.io/bible-backend:<GOOD_SHA>"

# 4. Verify
curl -sf https://api.voxquieta.org/health/live && echo OK
```

Once the app is healthy again, land the real fix as a normal PR — the next `main` deploy
will overwrite this manual revision with the fixed image anyway, so there's nothing to
"undo" afterwards.

## 📝 License

MIT License - see repository root for details.
