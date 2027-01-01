# =============================================================================
# Variables for Azure Vox Quieta Deployment
# =============================================================================

# -----------------------------------------------------------------------------
# Azure Configuration
# -----------------------------------------------------------------------------

variable "subscription_id" {
  description = "Azure Subscription ID"
  type        = string
}

variable "location" {
  description = "Azure region for resources"
  type        = string
  default     = "northeurope" # Changed from westeurope due to availability
}

variable "db_location" {
  description = "Azure region for PostgreSQL (may differ due to availability restrictions)"
  type        = string
  default     = "" # Empty means use same as 'location'
}

variable "project_name" {
  description = "Project name used for resource naming"
  type        = string
  default     = "bible-app"

  validation {
    condition     = can(regex("^[a-z0-9-]+$", var.project_name))
    error_message = "Project name must contain only lowercase letters, numbers, and hyphens."
  }
}

variable "tags" {
  description = "Additional tags to apply to resources"
  type        = map(string)
  default     = {}
}

variable "resource_suffix" {
  description = "Override the random resource suffix (useful when importing existing resources)"
  type        = string
  default     = ""

  validation {
    condition     = var.resource_suffix == "" || can(regex("^[a-z0-9]{6}$", var.resource_suffix))
    error_message = "Resource suffix must be exactly 6 lowercase alphanumeric characters."
  }
}

# -----------------------------------------------------------------------------
# PostgreSQL Configuration
# -----------------------------------------------------------------------------

variable "db_admin_username" {
  description = "PostgreSQL administrator username"
  type        = string
  default     = "bibleadmin"

  validation {
    condition     = !contains(["admin", "administrator", "root", "azure_superuser", "azure_pg_admin"], var.db_admin_username)
    error_message = "Username cannot be a reserved PostgreSQL name."
  }
}

variable "db_admin_password" {
  description = "PostgreSQL administrator password (min 8 chars, must include uppercase, lowercase, number)"
  type        = string
  sensitive   = true

  validation {
    condition     = length(var.db_admin_password) >= 8
    error_message = "Password must be at least 8 characters long."
  }
}

variable "db_app_password" {
  description = "Password of the least-privilege app login voxquieta_app (BITB-481). Empty = the app keeps using the administrator login."
  type        = string
  sensitive   = true
  default     = ""

  validation {
    condition     = var.db_app_password == "" || length(var.db_app_password) >= 16
    error_message = "db_app_password must be empty or at least 16 characters long."
  }
}

variable "db_name" {
  description = "Name of the application database"
  type        = string
  default     = "bibleapp"
}

variable "client_ip" {
  description = "Your IP address for direct database access (optional, leave empty to skip)"
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# Container Apps - Backend Configuration
# -----------------------------------------------------------------------------

variable "backend_image" {
  description = "Docker image for backend (leave empty for placeholder)"
  type        = string
  default     = ""
}

variable "backend_cpu" {
  description = "CPU cores for backend container"
  type        = number
  default     = 0.5

  validation {
    condition     = contains([0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0], var.backend_cpu)
    error_message = "CPU must be one of: 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0"
  }
}

variable "backend_memory" {
  description = "Memory for backend container (format: 0.5Gi, 1Gi, etc.)"
  type        = string
  default     = "1Gi"
}

variable "backend_min_replicas" {
  description = "Minimum replicas for backend (0 enables scale-to-zero)"
  type        = number
  default     = 0
}

variable "backend_max_replicas" {
  description = "Maximum replicas for backend"
  type        = number
  default     = 2
}

variable "cors_origins" {
  description = "Additional CORS origins (comma-separated), e.g., 'https://example.com,https://app.example.com'"
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# Container Apps - Frontend Configuration
# -----------------------------------------------------------------------------

variable "frontend_image" {
  description = "Docker image for frontend (leave empty for placeholder)"
  type        = string
  default     = ""
}

variable "frontend_cpu" {
  description = "CPU cores for frontend container"
  type        = number
  default     = 0.25
}

variable "frontend_memory" {
  description = "Memory for frontend container"
  type        = string
  default     = "0.5Gi"
}

variable "frontend_min_replicas" {
  description = "Minimum replicas for frontend (0 enables scale-to-zero)"
  type        = number
  default     = 0
}

variable "frontend_max_replicas" {
  description = "Maximum replicas for frontend"
  type        = number
  default     = 2
}

# -----------------------------------------------------------------------------
# Custom Domain Configuration
# -----------------------------------------------------------------------------

variable "custom_domain_frontend" {
  description = "Custom domain for frontend (e.g., 'voxquieta.org'). Leave empty to skip."
  type        = string
  default     = ""
}

variable "custom_domain_backend" {
  description = "Custom domain for backend API (e.g., 'api.voxquieta.org'). Leave empty to skip."
  type        = string
  default     = ""
}

variable "cloudflare_origin_cert_frontend" {
  description = "Path to Cloudflare Origin Certificate PFX file for frontend custom domain. Leave empty to skip SSL binding."
  type        = string
  default     = ""
}

variable "cloudflare_origin_cert_backend" {
  description = "Path to Cloudflare Origin Certificate PFX file for backend custom domain. Leave empty to skip SSL binding."
  type        = string
  default     = ""
}

variable "cloudflare_origin_cert_password" {
  description = "Password for Cloudflare Origin Certificate PFX files (use empty string if no password)"
  type        = string
  default     = ""
  sensitive   = true
}

variable "cloudflare_origin_cert_hash" {
  description = "MD5 of the base64-encoded Cloudflare Origin Certificate, computed by the deploy workflow. Used as a stable trigger value on null_resource cert binds so a rotation forces re-binding. We do not use filemd5() on the decoded PFX because the workflow re-encrypts via openssl pkcs12 -export with random salt/IV, producing different bytes on every runner."
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# LLM Configuration
# -----------------------------------------------------------------------------

variable "llm_provider" {
  description = "LLM provider to use (claude, openrouter, or ollama)"
  type        = string
  default     = "openrouter"

  validation {
    condition     = contains(["claude", "openrouter", "ollama"], var.llm_provider)
    error_message = "LLM provider must be 'claude', 'openrouter', or 'ollama'."
  }
}

variable "claude_api_key" {
  description = "Anthropic Claude API key (required if llm_provider=claude)"
  type        = string
  default     = ""
  sensitive   = true
}

variable "openrouter_api_key" {
  description = "OpenRouter API key (required if llm_provider=openrouter)"
  type        = string
  default     = ""
  sensitive   = true
}

variable "alert_email" {
  description = <<-EOT
    Email address that receives critical Azure Monitor alerts (Container App
    restarts, log-query alerts on backend errors). This is the *backup*
    delivery channel for the case where GitHub Actions itself is degraded
    and prod-monitor.yml cannot send Telegram messages. Leave empty to
    disable Azure Monitor alert delivery (the action group + alerts are
    skipped entirely). Provided via repo secret TF_VAR_ALERT_EMAIL — kept
    sensitive so the value never appears in terraform plan/apply output.
  EOT
  type        = string
  default     = ""
  sensitive   = true
}

variable "monitor_probe_secret" {
  description = <<-EOT
    Shared secret that lets the synthetic monitor probe bypass Turnstile and
    rate limits via the X-Monitor-Probe-Secret header. Must match the value
    sent by .github/workflows/prod-monitor.yml (repo secret MONITOR_PROBE_SECRET).
    Leave empty to disable bypass (the probe will then receive 403 from
    Turnstile in production).

    BITB-067 gap #6: this variable only gates whether the ACA `secret` block
    exists (for_each) — it is NOT the live value on the backend Container App.
    The real value is provisioned out-of-band, post-apply, by the "Populate
    probe secrets" step in azure-deploy.yml (az containerapp secret set), so
    rotating MONITOR_PROBE_SECRET never forces a backend app replacement.
  EOT
  type        = string
  default     = ""
  sensitive   = true
}

variable "openai_api_key" {
  description = <<-EOT
    OpenAI API key used by content safety's OpenAI Moderation (Stage 2 in
    keyword_only/hybrid modes and the ml_only failover when Llama Guard is
    down, BITB-272 / BITB-288). Repo secret OPENAI_API_KEY. Leave empty to
    disable: no secret, no env var, zero behaviour change.

    Same BITB-067 gap #6 pattern as monitor_probe_secret: this variable only
    gates whether the ACA `secret` block exists (for_each) — it is NOT the
    live value on the backend Container App. The real value is provisioned
    out-of-band, post-apply, by the "Populate out-of-band secrets" step in
    azure-deploy.yml (az containerapp secret set), so rotating the key never
    forces a backend app replacement.
  EOT
  type        = string
  default     = ""
  sensitive   = true
}

variable "smoke_probe_secret" {
  description = <<-EOT
    Separate, rotatable secret for the browser smoke test (BITB-064). Same
    X-Monitor-Probe-Secret header, but kept distinct from monitor_probe_secret
    so a leak (it transits an ephemeral CI browser) is revocable independently.
    Must match the repo secret SMOKE_PROBE_SECRET sent by
    .github/workflows/prod-browser-smoke.yml. Leave empty to disable.

    BITB-067 gap #6: this variable only gates whether the ACA `secret` block
    exists (for_each) — it is NOT the live value on the backend Container App.
    The real value is provisioned out-of-band, post-apply, by the "Populate
    probe secrets" step in azure-deploy.yml (az containerapp secret set), so
    rotating SMOKE_PROBE_SECRET never forces a backend app replacement.
  EOT
  type        = string
  default     = ""
  sensitive   = true
}

variable "telegram_chat_id" {
  description = <<-EOT
    Telegram chat/group ID for the Azure Monitor -> Telegram bridge (BITB-056),
    negative for groups. Reuse the existing TELEGRAM_CHAT_ID value via
    TF_VAR_TELEGRAM_CHAT_ID. Setting this enables the bridge (Key Vault + Logic
    App + logic_app_receiver); leave empty to keep Azure alert delivery
    email-only.

    The bot TOKEN is deliberately NOT a Terraform variable: it is written to
    Key Vault out-of-band by the deploy workflow (from the TELEGRAM_BOT_TOKEN
    repo secret) and fetched by the Logic App at run time via managed identity,
    so it never lands in terraform state. A chat id is only a routing
    identifier (useless without the bot token), so it is fine as a variable.
  EOT
  type        = string
  default     = ""
  sensitive   = true
}

variable "openrouter_model" {
  description = "OpenRouter model name (e.g., meta-llama/llama-3.3-70b-instruct)"
  type        = string
  default     = "meta-llama/llama-3.3-70b-instruct"
}

variable "openrouter_base_url" {
  description = "OpenRouter API base URL"
  type        = string
  default     = "https://openrouter.ai/api/v1"
}

# -----------------------------------------------------------------------------
# Azure OpenAI Configuration (for Embeddings)
# -----------------------------------------------------------------------------

variable "enable_azure_openai" {
  description = "Enable Azure OpenAI for embeddings (recommended, very cheap)"
  type        = bool
  default     = true
}

variable "openai_location" {
  description = "Azure region for OpenAI (may differ from main region due to availability)"
  type        = string
  default     = "eastus" # OpenAI is available in limited regions
}

variable "embedding_model_name" {
  description = "Azure OpenAI embedding model deployment name"
  type        = string
  default     = "text-embedding-3-small"
}

variable "embedding_model_version" {
  description = "Embedding model version"
  type        = string
  default     = "1"
}

variable "embedding_capacity" {
  description = "Embedding model capacity (tokens per minute in thousands)"
  type        = number
  default     = 120
}

# -----------------------------------------------------------------------------
# Security & Rate Limiting Configuration
# -----------------------------------------------------------------------------

variable "debug_mode" {
  description = "Enable debug mode (should be false for production)"
  type        = bool
  default     = false
}

variable "log_level" {
  description = "Application log level"
  type        = string
  default     = "INFO"

  validation {
    condition     = contains(["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"], var.log_level)
    error_message = "Log level must be DEBUG, INFO, WARNING, ERROR, or CRITICAL."
  }
}

variable "rate_limit_enabled" {
  description = "Enable rate limiting for API endpoints"
  type        = bool
  default     = true
}

variable "rate_limit_requests_per_minute" {
  description = "Maximum requests per IP per minute"
  type        = number
  default     = 20
}

variable "rate_limit_session_max_requests" {
  description = "Maximum total requests per session (lifetime limit, encourages breaks)"
  type        = number
  default     = 10
}

variable "rate_limit_open_paid_per_minute" {
  description = "Total paid calls per minute, all callers together, from endpoints without Turnstile: scripture search and chat finalize (BITB-482). 0 switches those paid calls off."
  type        = number
  default     = 60

  validation {
    condition     = var.rate_limit_open_paid_per_minute >= 0 && floor(var.rate_limit_open_paid_per_minute) == var.rate_limit_open_paid_per_minute
    error_message = "rate_limit_open_paid_per_minute must be a whole number, 0 or more."
  }
}

variable "content_filter_enabled" {
  description = "Enable content filtering for chat messages"
  type        = bool
  default     = true
}

variable "chat_follow_ups_enabled" {
  description = "Enable suggested follow-up question chips in chat responses (BITB-080). Off by default; measure with scripts/run_follow_up_eval.py (BITB-182) before enabling."
  type        = bool
  default     = false
}

variable "blocked_sample_capture_enabled" {
  description = "Store content-safety-blocked messages for filter tuning (BITB-326). Text is capped at blocked_sample_max_chars (500), deduplicated by hash, stored with a session-id hash only (no IP, user id or user agent) and deleted after blocked_sample_retention_days (30) by the daily pg_cron purge (scripts/migrations/005). Export with `make export-blocked-samples`. Off by default; production turns it on in terraform.tfvars."
  type        = bool
  default     = false
}

variable "web_follow_ups_enabled" {
  description = "Show the BITB-080 follow-up chips on the WEB client only. Baked into the frontend image at build time as NEXT_PUBLIC_FOLLOW_UPS_ENABLED: Next.js inlines NEXT_PUBLIC_* during `next build`, so azure-deploy.yml reads this flag from terraform.tfvars and passes it as a docker build-arg — it is NOT a runtime Container App env var. Android's gate is compile-time (CHAT_FOLLOW_UPS_ENABLED BuildConfig, PR #1217) and default-on since BITB-278 (per-build kill switch: -PchatFollowUpsEnabled=false). Flipping the web flag requires a frontend image rebuild to take effect."
  type        = bool
  default     = false
}

variable "max_message_length" {
  description = "Maximum length of chat messages"
  type        = number
  default     = 500
}

variable "content_safety_enabled" {
  description = "Enable ML-backed content safety pipeline (Llama Guard 3 via OpenRouter)"
  type        = bool
  default     = true
}

variable "tts_enabled" {
  description = "Show the on-device Listen (read aloud) button in web and Android clients (BITB-119)"
  type        = bool
  default     = true
}

variable "content_safety_mode" {
  description = "Content safety pipeline mode: keyword_only (fast, no external call), ml_only (keyword + Llama Guard ~270ms), hybrid (keyword + Llama Guard + Azure Content Safety)"
  type        = string
  default     = "ml_only"

  validation {
    condition     = contains(["keyword_only", "ml_only", "hybrid"], var.content_safety_mode)
    error_message = "content_safety_mode must be one of: keyword_only, ml_only, hybrid."
  }
}

variable "content_safety_fallback_slo_target" {
  description = "Max keyword-fallback share of content-safety checks over 7 days (BITB-290 SLO; owner to confirm). Error budget for the content_safety_fallback_burn_* alerts."
  type        = number
  default     = 0.005

  validation {
    condition     = var.content_safety_fallback_slo_target > 0 && var.content_safety_fallback_slo_target < 1
    error_message = "content_safety_fallback_slo_target must be a fraction strictly between 0 and 1 (e.g. 0.005 = 0.5%)."
  }
}

variable "llama_guard_primary_failure_alert_threshold" {
  description = "Failure share (0-1) of primary Llama Guard calls over 1h (min 10 attempts) above which llama_guard_primary_failure_rate fires (BITB-321: a dead primary is masked by the secondary)."
  type        = number
  default     = 0.5

  validation {
    condition     = var.llama_guard_primary_failure_alert_threshold > 0 && var.llama_guard_primary_failure_alert_threshold <= 1
    error_message = "llama_guard_primary_failure_alert_threshold must be a fraction in (0, 1] (e.g. 0.5 = 50%)."
  }
}

# -----------------------------------------------------------------------------
# OpenRouter Fallback Configuration
# -----------------------------------------------------------------------------

variable "openrouter_fallback_models" {
  description = "Comma-separated list of fallback models for OpenRouter"
  type        = string
  default     = "google/gemma-4-31b-it"
}

variable "openrouter_allow_fallbacks" {
  description = "Allow automatic fallback to paid models when free models are rate limited"
  type        = bool
  default     = true
}

# -----------------------------------------------------------------------------
# Application Insights (Monitoring)
# -----------------------------------------------------------------------------

variable "enable_application_insights" {
  description = "Enable Application Insights for monitoring and telemetry"
  type        = bool
  default     = false
}

# -----------------------------------------------------------------------------
# Budget Configuration
# -----------------------------------------------------------------------------

variable "create_budget_alert" {
  description = "Create budget alert for cost monitoring"
  type        = bool
  default     = true
}

variable "monthly_budget" {
  description = "Monthly budget limit in USD"
  type        = number
  default     = 50
}

variable "budget_alert_emails" {
  description = <<-EOT
    Email addresses that receive Azure budget alerts. Provided via repo secret
    TF_VAR_BUDGET_ALERT_EMAILS as a JSON array (e.g. '["alerts@example.com"]')
    so the value never lands in the checked-in terraform.tfvars. Marked
    sensitive so plan/apply output redacts it.
  EOT
  type        = list(string)
  default     = []
  sensitive   = true
}

# -----------------------------------------------------------------------------
# Email Notifications (SMTP2GO) Configuration
# -----------------------------------------------------------------------------

variable "smtp2go_enabled" {
  description = "Enable email notifications via SMTP2GO"
  type        = bool
  default     = false
}

variable "smtp2go_api_key" {
  description = "SMTP2GO API key (required if smtp2go_enabled=true)"
  type        = string
  default     = ""
  sensitive   = true
}

variable "smtp2go_sender_email" {
  description = "Sender email address for notifications"
  type        = string
  default     = "noreply@ai4you.sh"
}

variable "smtp2go_sender_name" {
  description = "Sender name for notifications"
  type        = string
  default     = "Vox Quieta"
}

variable "contact_notification_email" {
  description = "Email address to receive contact form notifications"
  type        = string
  default     = "support@voxquieta.org"
}

# -----------------------------------------------------------------------------
# Cloudflare Turnstile (Bot Protection) Configuration
# -----------------------------------------------------------------------------

variable "turnstile_enabled" {
  description = "Enable Cloudflare Turnstile bot protection"
  type        = bool
  default     = false
}

variable "turnstile_secret_key" {
  description = "Cloudflare Turnstile server-side secret key"
  type        = string
  default     = ""
  sensitive   = true
}

variable "turnstile_site_key" {
  description = "Cloudflare Turnstile client-side site key"
  type        = string
  default     = ""
}

# -----------------------------------------------------------------------------
# Azure AI Content Safety failover hop (BITB-294)
# -----------------------------------------------------------------------------

variable "enable_azure_content_safety" {
  description = "Provision Azure AI Content Safety and add the `azure` hop to the ml_only failover chain (BITB-294). Off until the owner sets it (after the privacy policy discloses it, BITB-353)."
  type        = bool
  default     = false
}

variable "azure_content_safety_sku" {
  description = "Azure AI Content Safety SKU: F0 (free, 5,000 text records/month; only ONE F0 account per subscription) or S0 (paid, per record)."
  type        = string
  default     = "F0"

  validation {
    condition     = contains(["F0", "S0"], var.azure_content_safety_sku)
    error_message = "azure_content_safety_sku must be F0 or S0."
  }
}

variable "azure_content_safety_location" {
  description = "Region for the Content Safety account. Empty = var.location."
  type        = string
  default     = ""
}

variable "azure_content_safety_timeout" {
  description = "Seconds before an Azure Content Safety call counts as a failed failover hop (AZURE_CONTENT_SAFETY_TIMEOUT)."
  type        = number
  default     = 3

  validation {
    condition     = var.azure_content_safety_timeout > 0
    error_message = "azure_content_safety_timeout must be greater than 0."
  }
}

variable "openai_moderation_category_thresholds" {
  description = "Per-category OpenAI Moderation block thresholds as JSON (OPENAI_MODERATION_CATEGORY_THRESHOLDS, BITB-391/394). Categories not listed use the global 0.5. Default: violence and violence/graphic block at 0.6."
  type        = string
  default     = "{\"violence\": 0.6, \"violence/graphic\": 0.6}"

  validation {
    condition     = can(jsondecode(var.openai_moderation_category_thresholds))
    error_message = "openai_moderation_category_thresholds must be valid JSON, e.g. {\"violence\": 0.6}."
  }
}

variable "content_safety_ml_failover_chain" {
  description = "Ordered ml_only failover chain (CONTENT_SAFETY_ML_FAILOVER_CHAIN). Empty = auto: \"openai_moderation,azure\" when enable_azure_content_safety, else \"openai_moderation\"."
  type        = string
  default     = ""

  validation {
    condition = var.content_safety_ml_failover_chain == "" || alltrue([
      for s in split(",", var.content_safety_ml_failover_chain) :
      contains(["openai_moderation", "azure"], lower(trimspace(s)))
    ])
    error_message = "content_safety_ml_failover_chain entries must each be openai_moderation or azure (comma-separated), or the whole value empty."
  }
}
