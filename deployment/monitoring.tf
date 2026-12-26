# -----------------------------------------------------------------------------
# Production monitoring & alerting (native Azure baseline)
# -----------------------------------------------------------------------------
#
# This is the *backup* delivery channel for production alerts. The primary
# channel is Telegram via .github/workflows/prod-monitor.yml, which catches
# functional failures (e.g. in-band SSE error chunks the way the OpenRouter
# 401 incident manifested). This Azure-native baseline covers the case where
# GitHub Actions itself is degraded. BITB-056 also pushes this baseline to
# Telegram (via the Logic App bridge below) so the backup channel matches.
#
# All resources are gated on var.alert_email being non-empty; leave it empty
# in non-prod to skip the email action group and downstream alerts entirely.
#
# Resources defined here:
#   - azurerm_monitor_action_group.ops_email
#       Email action group (+ Telegram logic_app_receiver when telegram_chat_id set).
#   - azurerm_key_vault.alerts + azurerm_logic_app_workflow/_trigger/_action_custom.telegram_* (BITB-056)
#       Bridge that reposts the common alert schema to Telegram. The bot token lives in
#       Key Vault (set out-of-band by the deploy workflow) and is read at run time via the
#       Logic App's managed identity, so it never enters terraform state. Gated on
#       telegram_enabled (= alerts_enabled && telegram_chat_id != "").
#   - azurerm_monitor_metric_alert.backend_preflight_availability
#       Wires the CORS-preflight azurerm_application_insights_standard_web_test
#       (defined in main.tf; 1 location, every 15 min since BITB-372) to the action
#       group. Without this, the web test runs but never alerts. The /health/ready
#       test and its alert (backend_availability) were retired in BITB-372.
#   - azurerm_monitor_metric_alert.backend_restarts
#       Fires when the backend container app reports >0 restarts in 15 min.
#   - azurerm_monitor_scheduled_query_rules_alert_v2.backend_errors (BITB-056)
#       ERROR-level backend log lines, categorised; shares backend-error-filter.kql
#       with the prod-monitor.yml log-scan job. Sev2 for hard-failure categories.
#       (BITB-223) PT5M survivor, (BITB-372) now PT15M for cost - actionable, 3am action:
#       investigate the inlined category/sample/RequestIds.
#   - azurerm_monitor_metric_alert.db_cpu/db_memory/db_storage/db_connections_failed (BITB-056)
#       Postgres flexible-server resource saturation (the conc~32 threshold knee) + disk-full.
#   - azurerm_monitor_metric_alert.db_storage_pregrow (BITB-232)
#       Sev3 warning at storage_percent >70% (15 min) — fires before auto-grow doubles the
#       disk. The post-grow event itself is caught by scripts/monitor/check_db_storage_size.py
#       (prod-deploy-drift.yml `db-storage-size` job).
#   - azurerm_monitor_scheduled_query_rules_alert_v2.scripture_search_latency_p95 (BITB-056)
#       Semantic-search p95 > 2000ms — the user-facing signal of the DB saturation knee.
#       (BITB-223) PT5M survivor, (BITB-372) now PT15M for cost - protects the BITB-062
#       latency work; 3am action: DB investigation.
#   - azurerm_monitor_scheduled_query_rules_alert_v2.scripture_fetch_latency_p95 (BITB-041, BITB-223)
#       Fires when p95 latency of verse/chapter DB reads exceeds 1000ms.
#       (BITB-223) demoted PT15M — latency quality trend, not an emergency.
#
#   - azurerm_monitor_scheduled_query_rules_alert_v2.llama_guard_primary_failure_rate (BITB-321)
#       Sev3, PT1H. Primary Llama Guard model failure share > var.llama_guard_primary_failure_alert_threshold
#       (default 50%, min 10 attempts) — catches a silently dead primary hidden by the secondary.
#
#   (BITB-223) REMOVED rules (destruction on next apply is intended):
#   - backend_unhandled_exceptions — 4th pager for the same event as backend_asgi_exceptions
#     + backend_errors + backend_5xx_rate; redundant.
#   - llama_guard_primary_failure_rate — removed here, then RE-ADDED by BITB-321 (the
#     "redundant" claim was wrong: the secondary model masks a dead primary from the
#     burn-rate rules and the probe). See the active entry above.
#   - backend_error_rate_other — "other" 4xx are client faults; actionable server-side
#     errors are covered by backend_errors.
#   - scripture_fetch_errors — redundant with scripture_pipeline_errors (same pipeline,
#     2 firings there vs 0 here in the 30-day evidence window).
#   - azurerm_monitor_scheduled_query_rules_alert_v2.scripture_grounding_errors (BITB-223)
#       Fires when scripture search / cited-verse resolution / grounding logs an
#       error. These code paths swallow exceptions (fail open to a verse-less
#       answer), so without this alert a broken search can run silently — exactly
#       how the "# nosec inside SQL" syntax-error regression went unnoticed.
#       (BITB-223) PT5M survivor, (BITB-372) now PT15M for cost - actionable, has a 3am action.
#   - azurerm_monitor_scheduled_query_rules_alert_v2.verse_grounding_paraphrase_brackets (BITB-053, BITB-223)
#       Observation alert: bracketed unquoted-paraphrase appends
#       (chat.verse_grounding.paraphrase_detections, bracketed=true applied=true)
#       clustering inside parenthetical references. Buffered (>20 per 1h bin) and
#       clustered (at least 2 such hourly bins in the 24h window) so a single stray
#       event never pages. Cosmetic; dormant until grounding_paraphrases_mode is set
#       to "append" per docs/HOW-TO-ROLLOUT-PARAPHRASE-GROUNDING.md.
#       (BITB-223) demoted to P1D — trend data, not a page. One evaluation period
#       only: Azure caps query look-back (window_duration x evaluation periods) at
#       48h, so the old 2-of-3 gate on a P1D window (72h) is rejected with a 400.
#   - azurerm_monitor_scheduled_query_rules_alert_v2.embedding_fallback_rate (BITB-143 Phase 2, BITB-223)
#       Fires when the embedding provider's circuit breaker records any retry,
#       timeout, or open-circuit event (providers/embedding_resilience.py). Chat
#       degrades to verse-less responses silently while this persists.
#       (BITB-223) demoted to PT15M — real signal, but the symptom is covered by
#       the GH verse-search probe; kept for diagnosis, not urgent paging.
#   - azurerm_monitor_scheduled_query_rules_alert_v2.content_safety_fallback_burn_fast (BITB-290)
#   - azurerm_monitor_scheduled_query_rules_alert_v2.content_safety_fallback_burn_slow (BITB-290)
#       Multi-window burn-rate alerts on the keyword-fallback SHARE of checked
#       messages (content_safety.fallback_total / content_safety.checks_total;
#       utils/content_safety.py). They REPLACE content_safety_fallback_rate
#       (BITB-061/BITB-223), which paged on any sustained fallback event with no
#       denominator. Fast: Sev2, 14.4x budget over 1h AND 15m (BITB-372). Slow: Sev3, 6x budget
#       over 6h AND 30m. Budget = var.content_safety_fallback_slo_target.
#   - azurerm_monitor_scheduled_query_rules_alert_v2.backend_client_rejection_spike (BITB-223)
#       Sev3 companion to backend_5xx_rate: 401/403/429 responses are excluded from
#       that Sev1 rule (they're expected — Turnstile bot-rejection, auth, rate-limit),
#       but a large spike in them can still mean a bot attack or a broken client-side
#       Turnstile flow, so this rule watches them separately at a much higher threshold.
#       (BITB-223) demoted to PT15M — abuse-pattern insurance (security-adjacent),
#       demoted rather than removed.
#   - azurerm_monitor_metric_alert.backend_cpu_high/backend_memory_high
#       Container App CPU/memory saturation (2026-07-21 audit finding: the Postgres
#       tier had db_cpu/db_memory alerts, but the backend Container App — 0.5 vCPU /
#       1Gi, scaling 0-2 replicas — had none. RestartCount only shows a crash-loop
#       AFTER the fact; these are the leading saturation signal for the compute tier
#       itself, mirroring db_cpu/db_memory below.
#   - azurerm_monitor_metric_alert.frontend_cpu_high/frontend_memory_high
#       Same as above for the frontend Container App. Sev3 (informational): frontend
#       is stateless Next.js SSR, much less likely to be the constrained resource
#       than backend, but cheap to cover symmetrically.
#   - azurerm_monitor_metric_alert.backend_replicas_at_max
#       Fires when the backend sits at var.backend_max_replicas (currently 2) for a
#       sustained 15 minutes — i.e. autoscaling has hit its ceiling and additional
#       load has nowhere to go. This is the direct "we are at capacity" signal that
#       CPU/memory/restart alerts can only imply indirectly.
#   - azurerm_monitor_scheduled_query_rules_alert_v2.chat_ttft_p95 (BITB-223)
#       p95 of llm.ttft_ms (time-to-first-token) exceeded 5000ms, sustained across 2
#       of 3 hourly evaluations over a 1h window. The 1h window + min-5-samples-per-bin
#       guard (not the 15min/no-minimum shape used for scripture search) is deliberate:
#       current chat volume is low enough that a tighter window would rarely have enough
#       samples for a percentile to be meaningful. User-facing complement to the
#       CPU/memory/replica signals above.
#       (BITB-223) demoted to PT1H — quality metric with no 3am action; gross
#       latency/outage is caught by the synthetic-chat probe (30s timeouts).
#
#   (BITB-372) COST CADENCE: only rate_limiter_fail_closed and backend_asgi_exceptions
#   still evaluate every PT5M (~$1.38/month each); every other former PT5M log-search
#   rule now runs PT15M (~$0.46/month). Guarded by tests/test_monitoring_alert_cadence.py.
#
#   (BITB-223) recalibrated rules (breach gating added; BITB-372 moved the cadence to PT15M):
#   - backend_5xx_rate — 15 minutes of sustained 5xx (three consecutive five-minute bins at
#     >=3 breaches each; PT15M frequency over a PT45M window since BITB-372) so deploy-time app-replacement blips don't page (BITB-067
#     gap #5). Sustained-window gating preferred over time-of-day suppression —
#     deploy windows vary.
#   - content_safety_fallback_rate — REMOVED in BITB-290, replaced by the two
#     content_safety_fallback_burn_* share-of-checks burn-rate rules (see above).
#   - backend_probe_failures — kept (BITB-224): it reads ContainerAppSystemLogs_CL
#     ReplicaUnhealthy, not the availability web tests. The web-test metric alert
#     (backend_preflight_availability) only fires while the web
#     test is Enabled; that is guarded by prod-deploy-drift.yml `webtests-enabled`.
#   - rate_limiter_fail_closed — untouched security fail-closed insurance (BITB-061).
#
#   - azurerm_monitor_scheduled_query_rules_alert_v2.db_pool_saturation (BITB-143)
#       Sev3 leading indicator: a replica's SQLAlchemy pool had >=80% of its ceiling
#       (pool_size + max_overflow) checked out in at least 2 five-minute bins of the last
#       30 minutes. Reads the db.connections.active observable gauge (registered in
#       scripture/database.py). Hard pool exhaustion still pages via the db_pool_timeout
#       category inside backend_errors above; this fires before that.

locals {
  alerts_enabled = var.alert_email != "" && var.enable_application_insights
  # BITB-056: the Azure-native action group also pushes to Telegram (so the backup
  # channel matches prod-monitor.yml) when a chat id is supplied. The bot token is
  # NOT a TF var — it lives in Key Vault (set out-of-band by the deploy workflow) and
  # is fetched by the Logic App at run time via managed identity, so it never enters
  # terraform state.
  telegram_enabled = local.alerts_enabled && var.telegram_chat_id != ""
}

resource "azurerm_monitor_action_group" "ops_email" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-ops-email"
  resource_group_name = azurerm_resource_group.main.name
  short_name          = "ops"

  email_receiver {
    name                    = "ops-email"
    email_address           = var.alert_email
    use_common_alert_schema = true
  }

  # BITB-056: deliver the same alerts to Telegram via the Logic App bridge below.
  # Gated on telegram_enabled so apply still succeeds when the Telegram vars are unset
  # (email-only). use_common_alert_schema keeps the payload shape the Logic App parses.
  dynamic "logic_app_receiver" {
    for_each = local.telegram_enabled ? [1] : []
    content {
      name                    = "telegram"
      resource_id             = azurerm_logic_app_workflow.telegram_alert[0].id
      callback_url            = azurerm_logic_app_trigger_http_request.telegram_alert[0].callback_url
      use_common_alert_schema = true
    }
  }

  tags = local.tags
}

# -----------------------------------------------------------------------------
# Azure Monitor -> Telegram bridge (BITB-056)
# -----------------------------------------------------------------------------
# Action-group webhooks post the Azure common alert schema, which Telegram's
# sendMessage API cannot consume directly. This Consumption Logic App accepts the
# alert payload on an HTTP trigger and reposts a formatted message to Telegram, so
# the Azure-native baseline (the channel that exists for when GitHub Actions is
# degraded) lands in the same chat as prod-monitor.yml. Gated on telegram_enabled.
#
# Secret handling: the bot token is NEVER a Terraform value. It is written to the
# Key Vault below by the deploy workflow (`az keyvault secret set`, from the
# TELEGRAM_BOT_TOKEN repo secret) and the Logic App fetches it at run time using its
# system-assigned managed identity. Terraform state therefore contains no token —
# only the vault name and a managed-identity grant.

data "azurerm_client_config" "current" {}

# Vault that holds the Telegram bot token. The secret VALUE is set out-of-band by
# the deploy workflow, so it is not declared as an azurerm_key_vault_secret (that
# would put the value back into state).
resource "azurerm_key_vault" "alerts" {
  count                      = local.telegram_enabled ? 1 : 0
  name                       = "${local.name_prefix}-akv-${local.resource_suffix}"
  location                   = azurerm_resource_group.main.location
  resource_group_name        = azurerm_resource_group.main.name
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  soft_delete_retention_days = 7
  purge_protection_enabled   = false

  tags = local.tags
}

# Deployer (the Terraform/az service principal) may set/read the token secret so the
# workflow's `az keyvault secret set` step works. Standalone resource (not an inline
# access_policy block) so it doesn't conflict with telegram_logic_app below — the
# azurerm provider forbids mixing inline and standalone access policies on one vault.
resource "azurerm_key_vault_access_policy" "telegram_deployer" {
  count        = local.telegram_enabled ? 1 : 0
  key_vault_id = azurerm_key_vault.alerts[0].id
  tenant_id    = data.azurerm_client_config.current.tenant_id
  object_id    = data.azurerm_client_config.current.object_id

  secret_permissions = ["Get", "List", "Set", "Delete", "Purge"]
}

resource "azurerm_logic_app_workflow" "telegram_alert" {
  count               = local.telegram_enabled ? 1 : 0
  name                = "${local.name_prefix}-telegram-alert"
  location            = azurerm_resource_group.main.location
  resource_group_name = azurerm_resource_group.main.name

  # System-assigned managed identity used to read the bot token from Key Vault.
  identity {
    type = "SystemAssigned"
  }

  tags = local.tags
}

# Grant the Logic App's managed identity read access to the token secret only.
resource "azurerm_key_vault_access_policy" "telegram_logic_app" {
  count        = local.telegram_enabled ? 1 : 0
  key_vault_id = azurerm_key_vault.alerts[0].id
  tenant_id    = azurerm_logic_app_workflow.telegram_alert[0].identity[0].tenant_id
  object_id    = azurerm_logic_app_workflow.telegram_alert[0].identity[0].principal_id

  secret_permissions = ["Get"]
}

# Let the Logic App's managed identity read query results from the workspace, so the
# Get_results action below can fetch the rows the alert matched (via the alert's
# linkToFilteredSearchResultsAPI, token audience https://api.loganalytics.io) and
# inline the sample + RequestIds into the Telegram message. Read-only, workspace-scoped.
#
# NOTE: creating a role assignment requires Microsoft.Authorization/roleAssignments/write
# at this scope, which the deploy SP's Contributor role does NOT include (Azure excludes
# it from Contributor by design). setup-github-spn.sh grants the deploy SP an extra
# narrow "User Access Administrator" role on this workspace for exactly this reason -
# see the "Service Principal" section in deployment/README.md. If you add another
# azurerm_role_assignment on a different resource, it needs the same extra grant on its
# scope or terraform apply will fail with AuthorizationFailed.
resource "azurerm_role_assignment" "telegram_logic_app_logs_reader" {
  count                = local.telegram_enabled ? 1 : 0
  scope                = azurerm_log_analytics_workspace.main.id
  role_definition_name = "Log Analytics Reader"
  principal_id         = azurerm_logic_app_workflow.telegram_alert[0].identity[0].principal_id
}

resource "azurerm_logic_app_trigger_http_request" "telegram_alert" {
  count        = local.telegram_enabled ? 1 : 0
  name         = "When_an_Azure_alert_fires"
  logic_app_id = azurerm_logic_app_workflow.telegram_alert[0].id

  # Permissive schema: the action group sends the common alert schema; we only read
  # a few fields from it, so accept any object rather than pinning the full schema.
  schema = jsonencode({
    type = "object"
  })
}

# Step 1: read the bot token from Key Vault using the Logic App's managed identity.
# Defined as a custom action because azurerm_logic_app_action_http cannot express
# ManagedServiceIdentity authentication. secureData hides the token from run history.
resource "azurerm_logic_app_action_custom" "telegram_get_token" {
  count        = local.telegram_enabled ? 1 : 0
  name         = "Get_token"
  logic_app_id = azurerm_logic_app_workflow.telegram_alert[0].id

  # The trigger and both actions each read-modify-write the same workflow definition;
  # serialize their creation so the azurerm provider doesn't race on parallel writes.
  depends_on = [azurerm_logic_app_trigger_http_request.telegram_alert]

  body = jsonencode({
    type = "Http"
    inputs = {
      method = "GET"
      uri    = "${azurerm_key_vault.alerts[0].vault_uri}secrets/telegram-bot-token?api-version=7.4"
      authentication = {
        type     = "ManagedServiceIdentity"
        audience = "https://vault.azure.net"
      }
    }
    runtimeConfiguration = {
      secureData = {
        properties = ["outputs"]
      }
    }
    runAfter = {}
  })
}

# Step 1b (parallel with Get_token): fetch the rows the alert matched so the
# message can inline the sample + RequestIds. Log-search alerts carry the result
# set as a re-runnable REST URL in the common alert schema
# (alertContext.condition.allOf[0].linkToFilteredSearchResultsAPI, an
# api.loganalytics.io query URL); we GET it with the Logic App's managed identity.
# Each log rule projects a single AlertSummary column, so the result is rows[0][0].
#
# Tolerant by design: metric alerts (and anything without that link) have no such
# URL, so this action fails/short-circuits — Send_to_Telegram's runAfter accepts
# Failed/Skipped and the message simply omits the sample line. Outputs are NOT
# marked secureData (unlike Get_token): the message reader needs body('Get_results').
#
# NOTE: if a future common-schema revision renames linkToFilteredSearchResultsAPI,
# switch this to POST https://api.loganalytics.io/v1/workspaces/{customerId}/query
# with the payload's searchQuery + window (both are in the schema).
resource "azurerm_logic_app_action_custom" "telegram_get_results" {
  count        = local.telegram_enabled ? 1 : 0
  name         = "Get_results"
  logic_app_id = azurerm_logic_app_workflow.telegram_alert[0].id

  # Serialize creation after Get_token (the trigger and each action read-modify-write
  # the same workflow definition); runtime order is independent and set by runAfter.
  depends_on = [azurerm_logic_app_action_custom.telegram_get_token]

  body = jsonencode({
    type = "Http"
    inputs = {
      method = "GET"
      uri    = "@{triggerBody()?['data']?['alertContext']?['condition']?['allOf'][0]?['linkToFilteredSearchResultsAPI']}"
      authentication = {
        type     = "ManagedServiceIdentity"
        audience = "https://api.loganalytics.io"
      }
    }
    # Runs at workflow start, in parallel with Get_token.
    runAfter = {}
  })
}

# Step 2: post to Telegram. The token is injected from the Get_token output at run
# time (@{body('Get_token')?['value']}) — it is never stored in the definition.
# Plain text (no parse_mode) so a stray '<' or '&' in a dynamic field can't make
# Telegram reject the message; coalesce guards fields absent for some alert types.
resource "azurerm_logic_app_action_custom" "telegram_send" {
  count        = local.telegram_enabled ? 1 : 0
  name         = "Send_to_Telegram"
  logic_app_id = azurerm_logic_app_workflow.telegram_alert[0].id

  # Serialize creation after Get_results (which chains off Get_token) to avoid
  # parallel workflow-definition writes.
  depends_on = [azurerm_logic_app_action_custom.telegram_get_results]

  body = jsonencode({
    type = "Http"
    inputs = {
      method  = "POST"
      uri     = "https://api.telegram.org/bot@{body('Get_token')?['value']}/sendMessage"
      headers = { "Content-Type" = "application/json" }
      body = {
        chat_id = var.telegram_chat_id
        # Plain text (no parse_mode). Two lines are appended to the base alert:
        #   1. the inline sample — but ONLY when the fetched result's first column is
        #      named "AlertSummary". Every log rule ends with `| project AlertSummary`
        #      (single column), so this is exact for them and empty for metric rules
        #      (whose first column is a count/measure), avoiding a stray bare number.
        #   2. a one-click "Details:" deep link (linkToFilteredSearchResultsUI).
        # Both degrade to '' when Get_results failed/was skipped or the field is absent.
        text = "@{concat('🚨 ', coalesce(triggerBody()?['data']?['essentials']?['monitorCondition'], 'Alert'), ' — ', coalesce(triggerBody()?['data']?['essentials']?['severity'], ''), ' ', coalesce(triggerBody()?['data']?['essentials']?['alertRule'], 'Azure Monitor alert'), decodeUriComponent('%0A'), coalesce(triggerBody()?['data']?['essentials']?['description'], ''), decodeUriComponent('%0A'), 'Fired: ', coalesce(triggerBody()?['data']?['essentials']?['firedDateTime'], ''), if(equals(coalesce(body('Get_results')?['tables']?[0]?['columns']?[0]?['name'], ''), 'AlertSummary'), concat(decodeUriComponent('%0A'), coalesce(body('Get_results')?['tables']?[0]?['rows']?[0]?[0], '')), ''), decodeUriComponent('%0A'), 'Details: ', coalesce(triggerBody()?['data']?['alertContext']?['condition']?['allOf'][0]?['linkToFilteredSearchResultsUI'], ''))}"
      }
    }
    runtimeConfiguration = {
      secureData = {
        properties = ["inputs"]
      }
    }
    # Wait for the token; tolerate any Get_results outcome so a missing/failed
    # results fetch never blocks the alert from reaching Telegram.
    runAfter = {
      Get_token   = ["Succeeded"]
      Get_results = ["Succeeded", "Failed", "Skipped"]
    }
  })
}

# The /health/ready availability test and its metric alert (backend_availability)
# were retired in BITB-372: Standard Web Test Execution billed ~$29/month in Nov 2026.
# /health/ready stays covered by the GitHub prod-monitor health probe (every 5 min)
# and backend_probe_failures.

# Wire the CORS-preflight web test (BITB-064) to the action group so a
# browser-only preflight failure (like the 2026-07-05 _IncludedRouter 500)
# pages via the always-on Azure-native path, independent of the GitHub cron
# cross-origin-smoke probe.
resource "azurerm_monitor_metric_alert" "backend_preflight_availability" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-preflight-failed"
  resource_group_name = azurerm_resource_group.main.name
  scopes = [
    azurerm_application_insights_standard_web_test.backend_preflight[0].id,
    azurerm_application_insights.main[0].id,
  ]
  description = "Backend CORS-preflight (OPTIONS /api/v1/chat/stream) availability test failing from its location (West Europe, every 15 min) — the browser-only failure signature of the _IncludedRouter/OTel incident."
  severity    = 1
  # BITB-372: the web test runs every 15 min from ONE location, so the window must
  # span a full run (PT15M) and a single failed location is the only possible count.
  frequency   = "PT5M"
  window_size = "PT30M" # >= 2x the 900s test interval, so scheduling jitter can't leave a window empty

  application_insights_web_test_location_availability_criteria {
    web_test_id           = azurerm_application_insights_standard_web_test.backend_preflight[0].id
    component_id          = azurerm_application_insights.main[0].id
    failed_location_count = 1
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# Backend container app restart alert. Restarts are normal during deploys but
# unexpected ones often signal OOM/crash-loop.
resource "azurerm_monitor_metric_alert" "backend_restarts" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-backend-restarts"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_container_app.backend.id]
  description         = "Backend Container App reported one or more restarts in the last 15 minutes."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "microsoft.app/containerapps"
    metric_name      = "RestartCount"
    aggregation      = "Total"
    operator         = "GreaterThan"
    threshold        = 0
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# Backend probe-failure alert.
#
# Container Apps logs readiness/liveness probe failures to ContainerAppSystemLogs_CL
# as ReplicaUnhealthy events. These never reach ContainerAppConsoleLogs_CL (so
# backend_errors can't see them) and do NOT increment RestartCount when the pod keeps
# failing readiness without being restarted (so backend_restarts can't see them either).
# That blind spot let a multi-week readiness incident — /health/ready timing out on slow
# upstream dependencies — run with no alert. This watches the platform probe signal
# directly. The query gates on a burst (> 10 in 15m) so single-replica blips during a
# deploy (a few "connection refused" at container start) do not page.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "backend_probe_failures" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-backend-probe-failures"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_log_analytics_workspace.main.id]
  severity             = 2
  description          = "The backend container failed its readiness/liveness probe (ReplicaUnhealthy) more than 10 times in the last 15 minutes. Usually /health/ready timing out on a slow dependency, or the container is unhealthy. These ContainerAppSystemLogs_CL events do not trigger RestartCount, so this is the only alert that covers them. The payload carries a sample probe-failure line."

  criteria {
    query                   = <<-KQL
      ContainerAppSystemLogs_CL
      | where ContainerAppName_s == "bible-app-backend"
      | where Reason_s == "ReplicaUnhealthy"
      | where Log_s has "probe failed"
      | summarize cnt = count(), Sample = any(Log_s)
      | where cnt > 10
      // Single AlertSummary column so the Telegram Logic App can read rows[0][0]
      // generically (see azurerm_logic_app_action_custom.telegram_get_results).
      | project AlertSummary = strcat('x', tostring(cnt), ' | ', substring(Sample, 0, 400))
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Backend error-log alert (BITB-056).
#
# Fires on ERROR-level backend log lines only. The error definition (the level
# filter + known-benign exclusion + RequestId/ErrorCategory extraction) lives in a
# single checked-in file shared with the prod-monitor.yml log-scan job so the two
# channels cannot drift; this rule just appends an aggregation tail. The previous
# version matched keyword substrings (traceback|internal server error|...) regardless
# of level, so it paged at Sev2 on handled/transient WARNINGs and multi-line stack
# dumps while carrying no sample/count/request-id to act on.
#
# This rule covers the hard-failure categories (everything except "other_error").
# (BITB-223) The Sev3 companion backend_error_rate_other (uncategorised ERROR noise)
# was removed: "other" 4xx are client faults and carry no server-side 3am action;
# actionable server-side errors are the categories this rule already pages on.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "backend_errors" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-backend-error-logs"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_log_analytics_workspace.main.id]
  severity             = 2
  description          = "Backend logged an actionable ERROR in the last 15 minutes. Category is one of: db_pool_timeout (DB connection-pool/server saturation), llm_all_models_down, chat_unhandled / chat_stream_unhandled (unhandled 5xx), verse_context_failed, scripture_search_failed, llm_provider_error. Per-category count, a sample log line and up to 5 RequestIds are inlined below, with a Details link to the full results."

  criteria {
    # Shared filter (ERROR-level + category extraction) + this rule's aggregation tail.
    query                   = <<-KQL
      ${file("${path.module}/azure-monitor/queries/backend-error-filter.kql")}
      | where TimeGenerated > ago(15m)
      | summarize cnt = count(), Sample = any(Log_s), RequestIds = make_set(RequestId, 5) by ErrorCategory
      | where ErrorCategory != "other_error"
      // Roll every matched category into one AlertSummary string (read as rows[0][0]
      // by the Telegram Logic App). Total>0 guards the empty-input case: a no-`by`
      // summarize over zero rows still emits one row, which would otherwise fire.
      | summarize AlertSummary = strcat_array(make_list(strcat('[', ErrorCategory, '] x', tostring(cnt), ' reqs=', strcat_array(RequestIds, ','), ' | ', substring(Sample, 0, 400))), '\n'), Total = sum(cnt)
      | where Total > 0
      | project AlertSummary
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Verse/chapter fetch error-rate alert (BITB-041): REMOVED in BITB-223.
# Fires-when: scripture.fetch.errors custom metric records any failure (timeout /
# db_error / empty_text). Redundant with scripture_pipeline_errors below (same
# chat scripture pipeline): 2 firings there vs 0 here over the 30-day evidence
# window, and that rule is now PT15M (BITB-372). Destruction on next apply is intended.

# Scripture grounding / search failure alert.
# The chat scripture pipeline fails open: _search_scripture, _resolve_cited_verses
# and _apply_verse_grounding each catch exceptions and degrade to a verse-less
# answer (no 5xx). This rule surfaces those swallowed failures by matching the
# exact log signatures they emit, so a broken search/grounding path can no longer
# run silently. Runs every 15 minutes over the last 15 minutes of backend logs (BITB-372).
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "scripture_grounding_errors" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-scripture-grounding-errors"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_log_analytics_workspace.main.id]
  severity             = 2
  description          = "Scripture search, cited-verse resolution, or verse grounding logged an error in the last 15 minutes (these paths fail open, so errors are otherwise invisible)."

  criteria {
    query                   = <<-KQL
      ContainerAppConsoleLogs_CL
      | where TimeGenerated > ago(15m)
      | where ContainerAppName_s == "${azurerm_container_app.backend.name}"
      | where Log_s matches regex "(?i)(scripture search failed|failed to resolve cited verse|verse grounding skipped|PostgresSyntaxError|InFailedSQLTransactionError|current transaction is aborted)"
      | extend RequestId = extract(@"\|\s*\[([^\]]*)\]\s*\|", 1, Log_s)
      | summarize cnt = count(), Sample = any(Log_s), RequestIds = make_set(RequestId, 5)
      | where cnt > 0
      // Single AlertSummary column for the Telegram Logic App (rows[0][0]); cnt>0
      // guards the empty-input row that a no-`by` summarize always emits.
      | project AlertSummary = strcat('x', tostring(cnt), ' reqs=', strcat_array(RequestIds, ','), ' | ', substring(Sample, 0, 400))
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Scripture pipeline error metric alert (BITB-055).
# Fires when any of the three fail-open exception handlers in the chat
# scripture pipeline (search / resolve / grounding) increments the
# scripture.pipeline.errors custom metric. Metric-based alerts are more
# reliable than the log-based scripture_grounding_errors rule above because
# they fire on the counter increment — not on a log keyword that may land on
# a different line from the | ERROR | level marker. Keep both as defence-in-depth.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "scripture_pipeline_errors" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-scripture-pipeline-errors"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 2
  description          = "A fail-open exception in the chat scripture pipeline (search/resolve/grounding) was caught and the response was silently degraded to verse-less. Emitted by scripture.pipeline.errors custom metric."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(15m)
      | where name == "scripture.pipeline.errors"
      | summarize total = sum(valueSum) by bin(timestamp, 5m)
      | where total > 0
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Verseless response SLI alert (BITB-055).
# Fires when a meaningful number of chat requests with include_search=True
# are served with zero DB context verses AND zero resolved citations —
# the exact silent-degradation signature of a broken retrieval path.
# (BITB-223) demoted to PT1H: quality drift with a "look at it next week"
# action, not a 3am page. Window widened to 1h (15-min bins), and the breach
# must recur in 2 of the last 4 bins (>=30 minutes of verseless serving)
# so a single noisy bin does not alert. Threshold of 10 per 15-min bin
# unchanged.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "chat_verseless_responses" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-chat-verseless-responses"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT1H"
  window_duration      = "PT1H"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 2
  description          = "More than 10 chat responses per 15-minute bin served with zero DB context verses AND zero resolved citations (chat.responses.verseless metric), recurring in 2 of the last 4 bins of the past hour — the silent-degradation signature of a broken scripture retrieval path. Quality drift (BITB-223): checked hourly, not paged."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(1h)
      | where name == "chat.responses.verseless"
      | summarize total = sum(valueSum) by bin(timestamp, 15m)
      | where total > 10
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 2
      number_of_evaluation_periods             = 4
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Verse/chapter fetch p95 latency alert (BITB-041).
# Fires when p95 of db.query.duration_ms for verse/chapter ops exceeds 1000ms.
# (BITB-223) demoted to PT15M: latency quality trend, not an emergency — a
# sustained drift is investigated on the next working day, not at 3am. Query
# window widened to match the 15-minute evaluation window (single p95 bin).
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "scripture_fetch_latency_p95" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-scripture-fetch-latency-p95"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 3
  description          = "p95 latency of verse/chapter DB reads exceeded 1000ms over the last 15 minutes (quality trend, BITB-223 — checked every 15 minutes, not paged)."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(15m)
      | where name == "db.query.duration_ms"
      | extend op = tostring(customDimensions["operation"])
      | where op in ("get_verse", "get_chapter")
      | summarize p95 = percentile(value, 95) by bin(timestamp, 15m)
      | where p95 > 1000
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# -----------------------------------------------------------------------------
# DB connection-pool saturation (BITB-143, shared with BITB-056 Phase 2)
# -----------------------------------------------------------------------------
# db.connections.active is an OpenTelemetry observable gauge sampling the live
# SQLAlchemy pool's checked-out count, with the pool ceiling (pool_size +
# max_overflow) as the pool.ceiling attribute. Sev3 leading indicator: >=80% of the
# ceiling in at least 2 five-minute bins (per replica) within the 30-minute window,
# so a single burst does not warn. Hard exhaustion already pages through the
# db_pool_timeout category in backend_errors. Look-back 30m x 1 period is far under
# Azure's 48h cap; PT15M cadence per BITB-372.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "db_pool_saturation" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-db-pool-saturation"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT30M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 3
  description          = "A backend replica had >=80% of its DB connection pool checked out in at least 2 five-minute bins over the last 30 minutes (leading indicator, BITB-143; pool exhaustion itself pages via backend_errors db_pool_timeout). What to do: compare db_pool_size/db_max_overflow in api/config.py with load, then check DB CPU/connections (db_cpu, db_connections_failed alerts) and slow queries (db.slow_queries, scripture search latency)."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(30m)
      | where name == "db.connections.active"
      | extend ceiling = todouble(customDimensions["pool.ceiling"])
      | where ceiling > 0
      | extend ratio = value / ceiling
      | summarize peak = max(ratio) by bin(timestamp, 5m), cloud_RoleInstance
      | where peak >= 0.8
      | summarize breaching_bins = count(), max_peak = max(peak) by cloud_RoleInstance
      | where breaching_bins >= 2
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# -----------------------------------------------------------------------------
# Database saturation / threshold-failure alerts (BITB-056)
# -----------------------------------------------------------------------------
# A concurrency load test of /api/v1/scripture/search showed a clean latency knee
# at concurrency ~32 (p95 4-8x baseline, ~0% errors) on the 2-vCore burstable
# B_Standard_B2s: pgvector HNSW search is CPU-bound, so DB CPU is the wall and the
# connection pool (size 10 + overflow 10) adds queue-wait above it. Previously NONE
# of the DB server's own metrics were alerted. These rules add the *leading* signals
# so the threshold is visible before users see errors. (Root-cause hardening — storage
# auto-grow, DB tier, pool retune — is tracked in main.tf and the BITB-056 story.)

# Primary leading signal: CPU is the wall for the CPU-bound HNSW search workload.
resource "azurerm_monitor_metric_alert" "db_cpu" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-db-cpu-high"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_postgresql_flexible_server.main.id]
  description         = "PostgreSQL CPU averaged >85% over 15 minutes — the leading indicator of the CPU-bound search saturation knee (measured at concurrency ~32). Sustained high CPU degrades search/chat latency before errors appear; consider a tier bump."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "Microsoft.DBforPostgreSQL/flexibleServers"
    metric_name      = "cpu_percent"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 85
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

resource "azurerm_monitor_metric_alert" "db_memory" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-db-memory-high"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_postgresql_flexible_server.main.id]
  description         = "PostgreSQL memory averaged >90% over 15 minutes. On a 4GB burstable this risks cache thrash (HNSW indexes spilling out of shared_buffers) and OOM."
  severity            = 3
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "Microsoft.DBforPostgreSQL/flexibleServers"
    metric_name      = "memory_percent"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 90
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# Disk-full is a hard write-failure cliff. auto_grow is being enabled (main.tf), but
# keep this as a backstop in case growth lags a fast fill.
resource "azurerm_monitor_metric_alert" "db_storage" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-db-storage-high"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_postgresql_flexible_server.main.id]
  description         = "PostgreSQL storage averaged >85% over 30 minutes. Past full, writes fail and the server can go read-only. auto_grow should absorb this; investigate if it is climbing despite auto-grow."
  severity            = 2
  frequency           = "PT15M"
  window_size         = "PT30M"

  criteria {
    metric_namespace = "Microsoft.DBforPostgreSQL/flexibleServers"
    metric_name      = "storage_percent"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 85
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# BITB-232: early warning for the auto-grow ratchet. db_storage (>85%) cannot catch it:
# auto-grow keeps the disk from staying full, and after a grow utilization *drops*.
resource "azurerm_monitor_metric_alert" "db_storage_pregrow" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-db-storage-pregrow"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_postgresql_flexible_server.main.id]
  description         = "BITB-232: PostgreSQL storage averaged >70% over 15 minutes. Warns BEFORE auto-grow doubles the disk (a permanent cost step; Azure cannot shrink it). The 85% db_storage alert cannot catch the ratchet because utilization drops after a grow. Threshold is tuned above the observed p95 (63.6%) so normal variance does not page. Investigate what is writing (backfill, bloat, WAL) before auto-grow makes it moot."
  severity            = 3
  frequency           = "PT15M" # BITB-223: sev3 next-day signal, no 3am action
  window_size         = "PT15M"

  criteria {
    metric_namespace = "Microsoft.DBforPostgreSQL/flexibleServers"
    metric_name      = "storage_percent"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 70
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# The hard form of the threshold cliff: the server rejecting connections.
resource "azurerm_monitor_metric_alert" "db_connections_failed" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-db-connections-failed"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_postgresql_flexible_server.main.id]
  description         = "PostgreSQL rejected one or more connections in the last 15 minutes (connections_failed > 0). This is the hard threshold breach — clients could not get a DB connection."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "Microsoft.DBforPostgreSQL/flexibleServers"
    metric_name      = "connections_failed"
    aggregation      = "Total"
    operator         = "GreaterThan"
    threshold        = 0
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# Direct user-facing signal of the measured knee: semantic-search p95. The load test
# baseline p95 was ~0.5s and the degraded knee at concurrency ~32 was ~1.9-2.1s, so a
# sustained p95 > 2000ms means we are at/over the saturation threshold. Uses the
# existing db.search.duration_ms histogram (api/scripture/repository.py) — no app change.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "scripture_search_latency_p95" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-scripture-search-latency-p95"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 2
  description          = "p95 of pgvector semantic search (db.search.duration_ms) exceeded 2000ms over the last 15 minutes — the search saturation knee measured at concurrency ~32. Indicates the DB is CPU-bound under load; check the db-cpu-high alert and consider a tier bump / pool retune."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(15m)
      | where name == "db.search.duration_ms"
      | summarize p95 = percentile(value, 95) by bin(timestamp, 5m)
      | where p95 > 2000
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Unquoted-paraphrase nested-parens observation alert (BITB-053).
# In "append" mode, pass 2 of verse grounding appends canonical verse text right
# after a reference. When the reference is parenthesised — e.g. "(Isaia 41:10)" —
# the append lands before the closing bracket and nests:
# (Isaia 41:10 ("Non temere…")). This is cosmetic (offsets are safe), so rather
# than re-engineer the insertion point blindly we measure it via the
# chat.verse_grounding.paraphrase_detections counter (bracketed + applied
# dimensions). NOTE: grounding_paraphrases_mode ships as "detect" (count only,
# no text edits — applied=false), so this alert stays dormant until the mode is
# switched to "append" per docs/HOW-TO-ROLLOUT-PARAPHRASE-GROUNDING.md — at
# which point this rule is the guardrail that tells us if the edge is real.
#
# Buffer + clustering (deliberately not a hair-trigger on a single event):
#   - buffer: an hourly bin must accrue > 20 bracketed appends to count as a
#     breach (same 5-per-15-min rate as before, scaled to the wider bin), so
#     one-off coincidences are ignored.
#   - clustering: the breach must recur in at least 2 of the last 3 hourly
#     evaluations before alerting, so a lone noisy bin does not alert.
# (BITB-223) demoted to P1D evaluation over a 24h window — niche cosmetic
# quality-regression counter (BITB-053); trend data, not a page.
# Severity 3. Retune the bin threshold / failing-period ratio once a baseline
# exists, or remove the rule if the edge proves negligible.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "verse_grounding_paraphrase_brackets" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-verse-grounding-paraphrase-brackets"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "P1D"
  window_duration      = "P1D"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 3
  description          = "BITB-053 unquoted-paraphrase appends are clustering inside parenthetical references (nested-parens artifact): >20 bracketed applied appends per 1h bin in at least 2 hourly bins over the last 24h. Cosmetic; daily observation alert (BITB-223), active only while grounding_paraphrases_mode is 'append'."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(24h)
      | where name == "chat.verse_grounding.paraphrase_detections"
      | extend bracketed = tostring(customDimensions["bracketed"])
      | extend applied = tostring(customDimensions["applied"])
      | where bracketed == "true" and applied == "true"
      | summarize total = sum(valueSum) by bin(timestamp, 1h)
      | where total > 20
    KQL
    time_aggregation_method = "Count"
    threshold               = 1
    operator                = "GreaterThan"

    # Clustering lives in the threshold (2+ hot hourly bins per day), not in
    # failing_periods: Azure rejects look-back > 48h, and P1D x 3 periods = 72h.
    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Embedding provider resilience alert (BITB-143 Phase 2).
# Fires when the embedding.fallback_total custom metric records any retry,
# timeout, or circuit-open event (providers/embedding_resilience.py). A
# sustained rate here means the embedding provider is degraded/down — chat
# requests degrade to verse-less responses per the
# EmbeddingCircuitOpenError handling in chat/service.py, which is otherwise
# silent (no 5xx), so this metric is the signal.
# (BITB-223) demoted to PT15M: real signal, but its user-facing symptom is
# already covered by the GitHub verse-search probe; kept for diagnosis,
# not urgent paging.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "embedding_fallback_rate" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-embedding-fallback-rate"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 2
  description          = "Embedding provider retries, timeouts, or circuit-open events (embedding.fallback_total metric) in the last 15 minutes (BITB-223: evaluated every 15 minutes, not paged). Chat requests are degrading to verse-less responses while this persists — see providers/embedding_resilience.py."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(15m)
      | where name == "embedding.fallback_total"
      | summarize total = sum(valueSum) by bin(timestamp, 5m)
      | where total > 0
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Rate limiter fail-closed alert (BITB-061 phase 3).
# api/utils/rate_limiter.py's PostgresStore is wrapped in a circuit breaker
# (5 consecutive failures / 30s cooldown, same shape as TurnstileVerifier's).
# A single isolated DB error just falls back to the in-memory store
# (rate_limiter.fallback_total, not alerted -- degraded but still enforcing
# something). Once the breaker opens, every rate-limit check fails CLOSED
# instead: real users get HTTP 429 "Rate limiter temporarily unavailable" on
# /chat and /chat/stream, with no other user-facing signal (it's not a 5xx,
# so the backend-5xx-rate alert never sees it). Before this, the three
# rate_limiter.* counters this migration added (db_error_total,
# fallback_total, fail_closed_total) had no alert or dashboard panel at all --
# unlike the near-identical embedding_fallback_rate alert above for the
# embedding circuit breaker. Severity 1 (not 2, like the embedding alert)
# because fail-closed means active rejection of chat traffic, not degraded
# service.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "rate_limiter_fail_closed" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-rate-limiter-fail-closed"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT5M"
  window_duration      = "PT10M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 1
  description          = "Postgres-backed rate limiter's circuit breaker is open and failing closed (rate_limiter.fail_closed_total metric) in the last 10 minutes -- chat requests are being rejected with HTTP 429 regardless of actual rate-limit state. Check Postgres connectivity/load; see api/utils/rate_limiter.py."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(10m)
      | where name == "rate_limiter.fail_closed_total"
      | summarize total = sum(valueSum) by bin(timestamp, 5m)
      | where total > 0
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Paid-call ceiling alert (BITB-482).
# /scripture/search and /chat/finalize can cost money and have no Turnstile check, so
# all callers together share rate_limit_open_paid_per_minute. Above it requests are
# still answered, without the paid step, so no error rate moves: this is the only
# signal. Real traffic stays far below the ceiling; reaching it means automated use or
# a ceiling that is too low. Only reason "ceiling" counts: "store_unavailable" is a
# database problem and rate_limiter_fail_closed covers that.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "open_paid_calls_ceiling" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-open-paid-calls-ceiling"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 2
  description          = "Paid calls from endpoints without Turnstile (scripture search, chat finalize) reached their total per-minute ceiling in the last 15 minutes. Requests are still answered, without the paid step. Check who is calling; if the traffic is real, raise rate_limit_open_paid_per_minute. See api/utils/open_paid_calls.py."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where name == "open_paid_calls.skipped_total"
      | where tostring(customDimensions["reason"]) == "ceiling"
      | summarize total = sum(valueSum)
      | where total > 0
      | project AlertSummary = strcat(tostring(toint(total)), ' paid calls skipped at the ceiling')
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# ---------------------------------------------------------------------------
# Backend catch-all error alerts (BITB-065).
#
# Before this, no alert keyed on backend HTTP 5xx or unhandled exceptions —
# the existing rules watch DB metrics, custom counters, and specific app ERROR
# log strings, but never the App Insights requests/exceptions tables or a
# generic 500. The 2026-07-05 _IncludedRouter incident (HTTP 500 on every CORS
# preflight) fell straight through that net. These three rules are the
# catch-all layer.
#
# IMPORTANT nuance from that incident: the crash was inside the OpenTelemetry
# ASGI middleware, in default_span_details(), BEFORE the request span is
# started — so App Insights recorded NO requests row for it. A requests-table
# 5xx alert therefore cannot see that specific class; the reliable signal is
# the uvicorn "Exception in ASGI application" console line (backend_asgi_exceptions
# below). All three are kept as defence-in-depth for the broader 5xx surface.
# ---------------------------------------------------------------------------

# HTTP 5xx rate (App Insights requests table). Catches any endpoint/method the
# app layer answers with a true 5xx, plus any other success==false event that
# ISN'T one of the expected client-rejection codes (401 auth, 403 Turnstile
# bot-verification — see require_turnstile() in api/utils/turnstile.py — and
# 429 rate-limit). Those three are excluded here because they fire routinely
# under normal operation (stale/late Turnstile tokens, bot/scanner traffic,
# BITB-061's fail-closed Turnstile change) and are not backend failures; see
# backend_client_rejection_spike below for a higher-threshold view of them.
#
# (BITB-223) RECALIBRATED: previously 3+ breaches in a single 10-minute window,
# which paged 42 times in 30 days - mostly deploy-time app-replacement blips
# (the brief 502/503 window while Container Apps swaps revisions; BITB-067
# gap #5 documented this class). Now requires a SUSTAINED 15-minute breach:
# >=3 5xx in each of three consecutive 5-minute bins. A real outage (e.g. the
# 2026-07-05 _IncludedRouter class) is continuous and still pages; a one-or-two-minute
# deploy blip does not. Sustained-window gating chosen over time-of-day suppression
# because deploy windows vary. Severity 1 unchanged.
#
# (BITB-372) Cost: evaluated every 15 minutes (a PT5M rule bills ~3x). To keep SLIDING
# semantics at that cadence, each evaluation looks back 45 minutes (billing follows the
# frequency, not the window), builds a zero-filled series of COMPLETE 5-minute bins
# (the in-progress bin is excluded) and alerts when any three consecutive bins each
# hold >=3 5xx. Every triple of bins is seen by two evaluations, so ingestion lag on
# the newest bin cannot make a breach slip out of the window. Detection: within <=15 min
# (+ ingestion lag) of the third bad bin completing, i.e. ~15-35 min after outage onset
# (was ~15-20 min at PT5M; accepted by the owner for the cost cut). A tumbling 15-minute
# window would have missed an outage straddling two evaluations. Look-back 45m x 1
# period is far under Azure's 48h cap.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "backend_5xx_rate" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-backend-5xx-rate"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT45M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 1
  description          = "Backend returned HTTP 5xx, or another success==false response that isn't an expected client rejection (401/403/429), at >=3 requests per 5 minutes, sustained for the last 15 minutes (3 consecutive 5-minute windows). Broad catch-all for server-side failures not covered by the specific metric/log alerts. Turnstile/bot 403s, auth 401s, and rate-limit 429s are excluded — see backend_client_rejection_spike for those. Deploy-time app-replacement blips (seconds of 502s) do not sustain 15 minutes. NOTE: a crash inside the OTel ASGI middleware records no requests row — see backend_asgi_exceptions for that class."

  criteria {
    query                   = <<-KQL
      requests
      | where timestamp > ago(45m)
      | where toint(resultCode) >= 500
          or (success == false and toint(resultCode) !in (401, 403, 429))
      // Zero-filled 5-minute series of complete bins (to bin(now(), 5m) excludes the
      // in-progress bin; an empty bin is 0, never a missing row) (BITB-372).
      | make-series total = count() default=0 on timestamp from bin(ago(45m), 5m) to bin(now(), 5m) step 5m
      | mv-expand timestamp to typeof(datetime), total to typeof(long)
      | order by timestamp asc
      | serialize
      | extend prev1 = prev(total, 1), prev2 = prev(total, 2)
      | where total >= 3 and prev1 >= 3 and prev2 >= 3
      // Rows only on a breach; AlertSummary first so the Telegram Logic App can inline it.
      | project AlertSummary = strcat('5xx sustained: ', tostring(prev2), ', ', tostring(prev1), ', ', tostring(total), ' in three consecutive 5-min bins ending ', tostring(timestamp))
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Unhandled-exceptions alert (App Insights exceptions table): REMOVED in BITB-223.
# Was: 3+ unhandled server exceptions in 10 minutes. Redundant — a 4th pager for
# the same real incidents: backend_asgi_exceptions (uvicorn ASGI-layer line),
# backend_errors (categorised ERROR logs) and backend_5xx_rate (requests table)
# all fired on the same events in the 30-day evidence window. Destruction on
# next apply is intended. The ASGI middleware crash class never reaches the
# exceptions table anyway (no span is started) — backend_asgi_exceptions is the
# reliable signal for it and stays at PT5M.

# ASGI-layer exceptions (backend console logs). The in-telemetry catch for the
# _IncludedRouter class: a crash above the app (OTel/CORS middleware) never
# reaches a bible_app logger, so it produces no "| ERROR |"-formatted line (the
# backend_errors filter misses it) and no requests row (backend_5xx_rate misses
# it). It DOES produce a uvicorn.error "Exception in ASGI application" console
# line — which is what this rule keys on. Severity 1: any ASGI exception is a
# request the server could not handle.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "backend_asgi_exceptions" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-backend-asgi-exceptions"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT5M"
  window_duration      = "PT10M"
  scopes               = [azurerm_log_analytics_workspace.main.id]
  severity             = 1
  description          = "An ASGI-layer exception ('Exception in ASGI application' from uvicorn, or a bare Traceback) appeared in backend logs in the last 10 minutes. This is the signature of a crash ABOVE the app — OTel/CORS middleware — that the | ERROR | log filter and the requests-table alert both miss. The 2026-07-05 _IncludedRouter 500 on CORS preflight emitted exactly this line."

  criteria {
    query                   = <<-KQL
      ContainerAppConsoleLogs_CL
      | where TimeGenerated > ago(10m)
      | where ContainerAppName_s == "${azurerm_container_app.backend.name}"
      | where Log_s has "Exception in ASGI application"
          or Log_s contains "Traceback (most recent call last)"
      | summarize cnt = count(), Sample = any(Log_s)
      | where cnt > 0
      // Single AlertSummary column for the Telegram Logic App (rows[0][0]); cnt>0
      // guards the empty-input row. 600 chars of the traceback inline; the full
      // text is one click away via the "Details:" link the Logic App appends.
      | project AlertSummary = strcat('x', tostring(cnt), ' | ', substring(Sample, 0, 600))
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Client-rejection spike (401/403/429). These are excluded from backend_5xx_rate
# above because they're expected under normal operation — Turnstile bot-verification
# (require_turnstile() in api/utils/turnstile.py, especially first-attempt 403s from
# Android clients whose Turnstile WebView hasn't produced a token yet), auth
# rejections, and rate-limiting. BITB-061 also made Turnstile fail CLOSED on
# transient siteverify errors, which increases 403 volume further. A high enough
# spike can still mean something real (a bot attack, or a client-side Turnstile
# flow that's broken rather than just occasionally racy), so this rule watches
# them separately at a much higher, non-paging-on-normal-noise threshold.
# Severity 3 (informational): still routes through the same action group as
# every other alert in this file (no severity-based routing exists here), so
# noise control comes entirely from the threshold, not the severity label.
# Threshold is a starting guess; tune once a baseline is observed.
# (BITB-223) demoted to PT15M: abuse-pattern insurance (security-adjacent) —
# demoted, not removed, and the threshold (30+ rejections) kept non-paging on
# routine noise.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "backend_client_rejection_spike" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-backend-client-rejection-spike"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT15M"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 3
  description          = "30+ requests in the last 15 minutes rejected with 401/403/429 (auth, Turnstile bot-verification, or rate-limit). These are expected in small numbers and are excluded from backend_5xx_rate; a spike this large may indicate a bot attack or a broken client-side Turnstile flow rather than routine noise. Threshold is a starting guess — tune once a baseline is observed. (BITB-223: evaluated every 15 minutes.)"

  criteria {
    query                   = <<-KQL
      requests
      | where timestamp > ago(15m)
      | where toint(resultCode) in (401, 403, 429)
      | summarize total = count() by bin(timestamp, 15m)
      | where total >= 30
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Frontend client-error spike (BITB-066). The web frontend reports JS/render/API
# errors to /api/v1/client-errors, which emits the client.errors_total metric.
# A spike means many real browsers are failing at once (e.g. a browser-only
# outage the backend request path can't see) — the client-side complement to the
# backend catch-all alerts. Threshold is deliberately a spike, not per-error, so
# individual users' transient network blips don't page; tune once a baseline
# exists.
# (BITB-223) demoted to PT1H: actionable (debugging JS errors) but never an
# emergency — the BITB-066 reporter also feeds client.errors_total for
# diagnosis; checked hourly.
# Rejected reports never reach client.errors_total (BITB-346): no alert covers them,
# see the query in docs/USAGE_TRACKING.md ("Rejected client telemetry").
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "frontend_client_errors" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-frontend-client-errors"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT1H"
  window_duration      = "PT1H"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 2
  description          = "More than 20 client-side error reports (client.errors_total) per 15-minute bin over the last hour, recurring in 2 of the last 4 bins — a spike of browser-side JS/render/API failures, e.g. a browser-only outage. Emitted by the frontend error reporter (BITB-066). (BITB-223: evaluated hourly, not paged.)"

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(1h)
      | where name == "client.errors_total"
      | summarize total = sum(valueSum) by bin(timestamp, 15m)
      | where total > 20
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 2
      number_of_evaluation_periods             = 4
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# Content safety keyword-fallback SLO burn-rate alerts (BITB-290; replace
# content_safety_fallback_rate from BITB-061/BITB-223).
#
# SLO: at most var.content_safety_fallback_slo_target (default 0.5%, owner to
# confirm) of messages screened by ContentSafetyService.check() may degrade to
# the local keyword-only filter, measured over 7 days. Numerator:
# content_safety.fallback_total (keyword-fallback decisions only, BITB-272).
# Denominator: content_safety.checks_total (one per screened message, BITB-290).
# Azure caps alert look-back at 48h, so the 7-day budget is enforced through
# Google-SRE multi-window burn rates instead of a direct 7d query:
#   fast: 14.4x budget over 1h AND 15m (default 7.2% share)  -> Sev2, PT15M (BITB-372)
#   slow:  6x   budget over 6h AND 30m (default 3% share)    -> Sev3, PT15M
# The short window stops the alert staying red after recovery. (BITB-372: the
# fast rule's short window and evaluation cadence moved 5m -> 15m for cost.) A low-traffic
# guard (>= 3 fallbacks in the long window) stops a single fallback among a
# handful of messages from paging. (BITB-223) removed the any-fallback rule's
# noise by sustained-window gating; this is the principled replacement.
# (BITB-314) Both rules drop rows labelled synthetic="true" (monitor and smoke
# probes), so neither the numerator nor the denominator counts them. Rows without
# the label are real traffic and still count.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "content_safety_fallback_burn_fast" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-content-safety-fallback-burn-fast"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT1H"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 2
  description          = "Keyword-fallback share of checked messages (content_safety.fallback_total / content_safety.checks_total) is burning the ${var.content_safety_fallback_slo_target} SLO error budget at 14.4x over BOTH the 1h and 15m windows (min 3 fallbacks in the long window, to ignore low-traffic noise). Replaces the BITB-223 any-fallback rule content_safety_fallback_rate (BITB-290). See docs/HOW-TO-ENABLE-CONTENT-SAFETY.md and the Content Safety section of the performance workbook."

  criteria {
    query                   = <<-KQL
      let slo = ${var.content_safety_fallback_slo_target};
      let burn = 14.4;
      let m = customMetrics
        | where timestamp > ago(1h)
        | where name in ("content_safety.fallback_total", "content_safety.checks_total")
        | where tostring(customDimensions["synthetic"]) != "true";
      let long_w = m
        | summarize fb = sumif(valueSum, name == "content_safety.fallback_total"),
                    chk = sumif(valueSum, name == "content_safety.checks_total");
      let short_w = m
        | where timestamp > ago(15m)
        | summarize sfb = sumif(valueSum, name == "content_safety.fallback_total"),
                    schk = sumif(valueSum, name == "content_safety.checks_total");
      long_w
      | extend dummy = 1
      | join kind=inner (short_w | extend dummy = 1) on dummy
      | where chk > 0 and schk > 0 and fb >= 3
      | where todouble(fb) / todouble(chk) > burn * slo and todouble(sfb) / todouble(schk) > burn * slo
      | project fb, chk, share = todouble(fb) / todouble(chk), sfb, schk
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

resource "azurerm_monitor_scheduled_query_rules_alert_v2" "content_safety_fallback_burn_slow" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-content-safety-fallback-burn-slow"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT15M"
  window_duration      = "PT6H"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 3
  description          = "Keyword-fallback share of checked messages (content_safety.fallback_total / content_safety.checks_total) is burning the ${var.content_safety_fallback_slo_target} SLO error budget at 6x over BOTH the 6h and 30m windows (min 3 fallbacks in the long window, to ignore low-traffic noise). Replaces the BITB-223 any-fallback rule content_safety_fallback_rate (BITB-290). See docs/HOW-TO-ENABLE-CONTENT-SAFETY.md and the Content Safety section of the performance workbook."

  criteria {
    query                   = <<-KQL
      let slo = ${var.content_safety_fallback_slo_target};
      let burn = 6;
      let m = customMetrics
        | where timestamp > ago(6h)
        | where name in ("content_safety.fallback_total", "content_safety.checks_total")
        | where tostring(customDimensions["synthetic"]) != "true";
      let long_w = m
        | summarize fb = sumif(valueSum, name == "content_safety.fallback_total"),
                    chk = sumif(valueSum, name == "content_safety.checks_total");
      let short_w = m
        | where timestamp > ago(30m)
        | summarize sfb = sumif(valueSum, name == "content_safety.fallback_total"),
                    schk = sumif(valueSum, name == "content_safety.checks_total");
      long_w
      | extend dummy = 1
      | join kind=inner (short_w | extend dummy = 1) on dummy
      | where chk > 0 and schk > 0 and fb >= 3
      | where todouble(fb) / todouble(chk) > burn * slo and todouble(sfb) / todouble(schk) > burn * slo
      | project fb, chk, share = todouble(fb) / todouble(chk), sfb, schk
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# content_safety_fallback_rate: REMOVED in BITB-290 (was BITB-061, recalibrated in
# BITB-223). It paged on any sustained fallback event with no denominator; the two
# burn-rate rules above alert on the fallback share of checked messages instead.
# Destruction on next apply is intended.

# Llama-Guard primary-model failure-rate alert: re-added in BITB-321.
# BITB-223 removed it as "redundant" with the content_safety_fallback_burn_* rules and
# the GitHub content-safety probe. That reasoning was wrong: the secondary model
# recovers every request, so the keyword-fallback share stays at zero and the
# end-to-end probe passes while the primary fails on every call. BITB-321 found the
# primary dead for weeks (>= 2026-11-09) with no alert, costing ~+0.8s per chat turn
# and running moderation on the less-validated secondary model.
# PT1H cadence/window is the cheapest option (BITB-372); do not shorten it.
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "llama_guard_primary_failure_rate" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-llama-guard-primary-failure-rate"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT1H"
  window_duration      = "PT1H"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 3
  description          = "The primary Llama Guard model failed on more than ${var.llama_guard_primary_failure_alert_threshold * 100}% of calls over the last hour (min 10 attempts, llama_guard.primary_result_total outcome=failed). The secondary model is masking it: requests still succeed, so the keyword-fallback burn alerts and the content-safety probe stay green, but every chat turn pays ~+0.8s and moderation runs on the less-validated secondary (BITB-321). See docs/HOW-TO-ENABLE-CONTENT-SAFETY.md and run `make az-chat-stream-errors DAYS=1`."

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(1h)
      | where name == "llama_guard.primary_result_total"
      | summarize failed = sumif(valueSum, tostring(customDimensions["outcome"]) == "failed"),
                  total = sum(valueSum)
      | where total >= 10
      | extend share = todouble(failed) / todouble(total)
      | where share > ${var.llama_guard_primary_failure_alert_threshold}
      | project failed, total, share
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 1
      number_of_evaluation_periods             = 1
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}

# -----------------------------------------------------------------------------
# Container App resource-saturation alerts (2026-07-21 audit finding)
# -----------------------------------------------------------------------------
# Before this, the only microsoft.app/containerapps metric alert was
# backend_restarts — nothing watched CPU, memory, or replica-count saturation on
# either Container App. The backend runs 0.5 vCPU / 1Gi, autoscaling 0-2 replicas
# on a 10-concurrent-requests-per-replica rule (see main.tf), so a traffic surge
# maxes out at ~20 concurrent requests and degrades with no direct signal — only
# downstream symptoms (5xx rate, latency) would eventually page. These four rules
# add the leading indicators, mirroring the db_cpu/db_memory pattern above.

resource "azurerm_monitor_metric_alert" "backend_cpu_high" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-backend-cpu-high"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_container_app.backend.id]
  description         = "Backend Container App CPU averaged >85% over 15 minutes (allocation: ${var.backend_cpu} vCPU/replica). Leading indicator of compute saturation before latency/errors appear; consider scaling up cpu/memory or max_replicas."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "microsoft.app/containerapps"
    metric_name      = "CpuPercentage"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 85
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

resource "azurerm_monitor_metric_alert" "backend_memory_high" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-backend-memory-high"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_container_app.backend.id]
  description         = "Backend Container App memory averaged >90% over 15 minutes (allocation: ${var.backend_memory}/replica). Risks OOM kill/restart; consider raising backend_memory or investigating a leak."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "microsoft.app/containerapps"
    metric_name      = "MemoryPercentage"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 90
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# Direct "we are at capacity" signal: autoscaling has hit its ceiling
# (var.backend_max_replicas) and sustained it for 15 minutes, so any further
# load increase has nowhere to go. CPU/memory alerts above imply this
# indirectly per-replica; this is the fleet-level complement.
resource "azurerm_monitor_metric_alert" "backend_replicas_at_max" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-backend-replicas-at-max"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_container_app.backend.id]
  description         = "Backend Container App averaged >= ${var.backend_max_replicas} replicas (its configured max) over 15 minutes — autoscaling is pinned at the ceiling and cannot absorb further load. Consider raising backend_max_replicas."
  severity            = 2
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "microsoft.app/containerapps"
    metric_name      = "Replicas"
    aggregation      = "Average"
    operator         = "GreaterThanOrEqual"
    threshold        = var.backend_max_replicas
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# Sev3 (informational): frontend is stateless Next.js SSR, structurally much less
# likely than backend to be the constrained resource (no LLM/DB/embedding calls
# on its hot path), but cheap to cover symmetrically rather than leave a blind spot.
resource "azurerm_monitor_metric_alert" "frontend_cpu_high" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-frontend-cpu-high"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_container_app.frontend.id]
  description         = "Frontend Container App CPU averaged >85% over 15 minutes (allocation: ${var.frontend_cpu} vCPU/replica)."
  severity            = 3
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "microsoft.app/containerapps"
    metric_name      = "CpuPercentage"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 85
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

resource "azurerm_monitor_metric_alert" "frontend_memory_high" {
  count               = local.alerts_enabled ? 1 : 0
  name                = "${local.name_prefix}-frontend-memory-high"
  resource_group_name = azurerm_resource_group.main.name
  scopes              = [azurerm_container_app.frontend.id]
  description         = "Frontend Container App memory averaged >90% over 15 minutes (allocation: ${var.frontend_memory}/replica)."
  severity            = 3
  frequency           = "PT5M"
  window_size         = "PT15M"

  criteria {
    metric_namespace = "microsoft.app/containerapps"
    metric_name      = "MemoryPercentage"
    aggregation      = "Average"
    operator         = "GreaterThan"
    threshold        = 90
  }

  action {
    action_group_id = azurerm_monitor_action_group.ops_email[0].id
  }

  tags = local.tags
}

# Chat time-to-first-token p95 alert (2026-07-21 audit finding).
# llm.ttft_ms is recorded per streaming response (providers/{openrouter,ollama,
# claude}.py), but nothing alerted on it — only the DB-tier scripture-search p95
# had a latency alert, leaving the user-facing chat-latency signal uncovered.
#
# Shape deliberately: 1h window with a >=5-samples-per-bin guard (not the
# 15min/no-minimum shape used for scripture search) — current production chat
# volume is low (single-digit TTFT samples per hour at the time this was
# written), so a 15-min window with no minimum sample count would let one slow
# request masquerade as a p95 breach. Requiring the breach to recur in 2 of the
# last 3 evaluations keeps the alert statistically meaningful at current volume
# and should be tightened back toward the 15min/2000ms-style shape once traffic
# grows enough to support it.
# (BITB-223) demoted to PT1H evaluation — quality metric with no 3am action;
# gross latency/outage is caught by the synthetic-chat probe (30s timeouts).
resource "azurerm_monitor_scheduled_query_rules_alert_v2" "chat_ttft_p95" {
  count                = local.alerts_enabled ? 1 : 0
  name                 = "${local.name_prefix}-chat-ttft-p95"
  resource_group_name  = azurerm_resource_group.main.name
  location             = azurerm_resource_group.main.location
  evaluation_frequency = "PT1H"
  window_duration      = "PT1H"
  scopes               = [azurerm_application_insights.main[0].id]
  severity             = 3
  description          = "p95 of chat time-to-first-token (llm.ttft_ms) stayed above 5000ms over a 15-min bin (min 5 samples), sustained across 2 of the last 3 evaluations. User-facing complement to backend-cpu-high/backend-replicas-at-max — this is what a saturated backend or a degraded LLM provider looks like from the user's chair. (BITB-223: evaluated hourly, not paged.)"

  criteria {
    query                   = <<-KQL
      customMetrics
      | where timestamp > ago(1h)
      | where name == "llm.ttft_ms"
      | summarize samples = sum(valueCount), total_ms = sum(valueSum) by bin(timestamp, 15m)
      | where samples >= 5
      // valueSum/valueCount over 15m is an average, not a true p95 (Application
      // Insights pre-aggregates histogram records before this rule sees them) — an
      // approximation, same tradeoff scripture_search_latency_p95 accepts by
      // using percentile() over per-request `value` rows there. TTFT records one
      // row per streamed response (not the OTel histogram export used elsewhere),
      // so switch this to percentile(value, 95) if/when that changes.
      | extend avg_ms = total_ms / samples
      | where avg_ms > 5000
    KQL
    time_aggregation_method = "Count"
    threshold               = 0
    operator                = "GreaterThan"

    failing_periods {
      minimum_failing_periods_to_trigger_alert = 2
      number_of_evaluation_periods             = 3
    }
  }

  action {
    action_groups = [azurerm_monitor_action_group.ops_email[0].id]
  }

  tags = local.tags
}
