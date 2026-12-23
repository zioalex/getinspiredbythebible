# Every target except the two env-file rules (.env.local, .env.dev) is phony: none of them
# produces a file of its own name, so a stray file called `test` or `lint` must never make
# them silently "up to date". scripts/test_make_targets.py (make test-makefile) enforces this.
.PHONY: backlog backlog-changelog backlog-check az-lint clean-worktrees release-notes help venv install-hooks setup-dev lint format type-check security install-deps \
	test-backend test-frontend test check-all pre-commit alembic-roundtrip db-upgrade \
	android-test android-test-compose android-build android-build-prod android-lint android-clean \
	android-security-check ios-test ios-app-test \
	test-functional test-functional-local test-e2e test-e2e-local \
	follow-up-eval follow-up-checklist golden-test golden-live safety-golden-set \
	gen-opencode-config verify-opencode-config sync-opencode-configmap sync-opencode-workspace test-opencode-plugin \
	test-opencode-config-live test-opencode-config-live-selftest \
	parity-export parity-check parity-registry-check \
	test-kubeopencode-netpol verify-kubeopencode-netpol verify-llama-egress test-cluster-triage collect-k8s-diagnostics \
	test-dns-watchdog test-scripts deploy-dns-watchdog lint-kubeopencode-dev-image build-kubeopencode-dev-image \
	validate-env validate-env-strict export-blocked-samples export-feedback \
	clean clean-all fix-permissions update-baseline \
	check-env-production check-local-api-url \
	docker-up docker-up-gpu docker-up-dev docker-up-dev-gpu docker-up-prod docker-up-prod-gpu \
	docker-up-local-prod docker-up-local-prod-build docker-up-local-prod-acr-be \
	docker-down docker-down-dev docker-down-local-prod \
	docker-logs docker-logs-dev docker-logs-dev-init docker-logs-local-prod \
	docker-restart docker-restart-frontend docker-restart-api docker-restart-dev \
	docker-restart-dev-api docker-restart-dev-frontend docker-restart-local-prod-api \
	docker-reinit-dev-db docker-build docker-test docker-reset-db docker-reset-db-dev \
	functional-test functional-test-dev \
	docker-build-prod docker-build-prod-backend docker-build-prod-frontend docker-verify-frontend \
	docker-update-tfvars docker-deploy-prod docker-deploy-prod-quick docker-build-deploy-prod \
	docker-get-backend-url update-env-backend-url \
	az-acr-list-images az-acr-list-tags az-deployed-images az-image-info \
	db-backup-info db-backup db-backup-schema db-restore-verify db-restore-local \
	db-restore-new-server db-restore-same-server db-server-url db-rehearse-alembic db-delete-server \
	az-pg-add-ip az-pg-list-rules az-pg-remove-ip \
	az-logs-backend az-logs-frontend az-logs-backend-system az-logs-frontend-system \
	az-logs-backend-query az-logs-frontend-query az-chat-stream-errors \
	tf-check-version tf-init tf-plan tf-apply tf-apply-auto tf-destroy tf-fmt tf-validate \
	tf-output tf-refresh tf-state-list \
	repo-metrics audit-metrics test-makefile

# `make` with no target prints the help, never the first recipe that happens to follow.
.DEFAULT_GOAL := help

# Use bash for better compatibility
SHELL := /bin/bash

# Virtual environment
VENV := .venv
# Absolute, so VENV=/some/shared/venv (or a relative path) works from any `cd` in a recipe.
VENV_DIR := $(abspath $(VENV))
PYTHON := $(VENV_DIR)/bin/python
PIP := $(VENV_DIR)/bin/pip
PYTHON_VERSION := python3

# Interpreter for the repo-level scripts/ tooling (pytest/pyyaml). Prefer the project venv so
# the targets work on a laptop whose system python3 has neither; fall back to python3 on the
# KubeOpenCode dev-image pod, which has no venv but ships both.
SCRIPT_PYTHON := $(if $(wildcard $(PYTHON)),$(PYTHON),$(PYTHON_VERSION))

# Colors for output — use $(shell printf) so the actual ESC byte is captured,
# avoiding the literal "\033" text that echo leaves uninterpreted.
BLUE := $(shell printf '\033[0;34m')
GREEN := $(shell printf '\033[0;32m')
YELLOW := $(shell printf '\033[0;33m')
NC := $(shell printf '\033[0m') # No Color

help: ## Show this help message
	@echo '$(BLUE)Available commands:$(NC)'
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  $(GREEN)%-32s$(NC) %s\n", $$1, $$2}'

venv: ## Create virtual environment
	@# Recreate if: python missing, pip missing, or venv owned by a different uid
	@VENV_OK=1; \
	[ ! -f "$(PYTHON)" ] && VENV_OK=0; \
	[ ! -f "$(PIP)" ] && VENV_OK=0; \
	if [ -e "$(VENV)" ] && [ "$$(stat -c '%u' $(VENV) 2>/dev/null || stat -f '%u' $(VENV) 2>/dev/null)" != "$$(id -u)" ]; then \
		echo "$(YELLOW)⚠ $(VENV) owned by a different uid — will recreate$(NC)"; \
		VENV_OK=0; \
	fi; \
	if [ "$$VENV_OK" = "0" ]; then \
		echo "$(BLUE)Creating virtual environment...$(NC)"; \
		rm -rf $(VENV) 2>/dev/null || { echo "$(YELLOW)Cannot remove $(VENV) (permission denied). Run: sudo rm -rf $(VENV)$(NC)"; exit 1; }; \
		$(PYTHON_VERSION) -m venv $(VENV); \
		echo "$(GREEN)✓ Virtual environment created at $(VENV)$(NC)"; \
	else \
		echo "$(YELLOW)Virtual environment already exists$(NC)"; \
	fi

install-hooks: venv ## Install pre-commit hooks
	@echo "$(BLUE)Installing pre-commit hooks...$(NC)"
	@$(PIP) install -q pre-commit
	@$(VENV_DIR)/bin/pre-commit install
	@$(VENV_DIR)/bin/pre-commit install --hook-type commit-msg
	@$(VENV_DIR)/bin/pre-commit install --hook-type pre-push
	@echo "$(GREEN)✓ Pre-commit hooks installed$(NC)"

setup-dev: venv install-hooks ## Setup development environment
	@echo "$(BLUE)Setting up development environment...$(NC)"
	@echo "$(YELLOW)Installing Python dependencies...$(NC)"
	@$(PIP) install -q -r api/requirements-dev.txt
	@$(PIP) install -q ruff black mypy bandit isort safety detect-secrets
	@echo "$(YELLOW)Fixing frontend permissions (if needed)...$(NC)"
	@if [ -d "frontend/node_modules" ]; then \
		if [ "$$(stat -c '%U' frontend/node_modules 2>/dev/null || stat -f '%Su' frontend/node_modules 2>/dev/null)" != "$$(whoami)" ]; then \
			echo "$(YELLOW)Detected root-owned node_modules, fixing...$(NC)"; \
			sudo -n chown -R $$(whoami):$$(whoami) frontend/node_modules frontend/.next 2>/dev/null || true; \
		fi \
	fi
	@echo "$(YELLOW)Installing Node.js dependencies...$(NC)"
	@cd frontend && npm install
	@echo "$(GREEN)✓ Development environment ready$(NC)"
	@echo ""
	@echo "$(BLUE)To activate the virtual environment, run:$(NC)"
	@echo "  $(YELLOW)source $(VENV)/bin/activate$(NC)"

lint: install-deps ## Run all linters
	@echo "$(BLUE)Running linters...$(NC)"
	@echo "$(YELLOW)Python - Ruff$(NC)"
	@cd api && $(PYTHON) -m ruff check .
	@echo "$(YELLOW)Python - Black$(NC)"
	@cd api && $(PYTHON) -m black --check .
	@echo "$(YELLOW)Frontend - ESLint$(NC)"
	@cd frontend && npm run lint
	@echo "$(GREEN)✓ Linting complete$(NC)"

format: install-deps ## Auto-format all code
	@echo "$(BLUE)Formatting code...$(NC)"
	@echo "$(YELLOW)Python - Black$(NC)"
	@cd api && $(PYTHON) -m black .
	@echo "$(YELLOW)Python - isort$(NC)"
	@cd api && $(PYTHON) -m isort . --profile black
	@echo "$(YELLOW)Python - Ruff (auto-fix)$(NC)"
	@cd api && $(PYTHON) -m ruff check . --fix
	@echo "$(YELLOW)Frontend - Prettier$(NC)"
	@cd frontend && npx prettier --write "src/**/*.{ts,tsx,js,jsx,json,css,md}"
	@echo "$(GREEN)✓ Formatting complete$(NC)"

type-check: install-deps ## Run type checkers
	@echo "$(BLUE)Running type checkers...$(NC)"
	@echo "$(YELLOW)Python - MyPy$(NC)"
	@cd api && $(PYTHON) -m mypy . --ignore-missing-imports
	@echo "$(YELLOW)TypeScript$(NC)"
	@cd frontend && npx tsc --noEmit
	@echo "$(GREEN)✓ Type checking complete$(NC)"

security: install-deps ## Run security checks
	@echo "$(BLUE)Running security checks...$(NC)"
	@echo "$(YELLOW)Python - Bandit$(NC)"
	@cd api && $(PYTHON) -m bandit -r . -ll -i
	@echo "$(YELLOW)Python - Safety$(NC)"
	@cd api && $(PYTHON) -m safety check -r requirements.txt --ignore 70612 || true
	@echo "$(YELLOW)Node - npm audit$(NC)"
	@cd frontend && npm audit --audit-level=high || true
	@echo "$(YELLOW)Secrets detection$(NC)"
	@$(VENV_DIR)/bin/detect-secrets scan --baseline .secrets.baseline
	@echo "$(GREEN)✓ Security checks complete$(NC)"

install-deps: venv ## Install Python dependencies
	@# Sentinel imports: a venv that predates a newly-added requirement still
	@# satisfies an older sentinel, so install-deps no-ops and the new package
	@# is never installed. Add a sentinel here whenever a target starts
	@# depending on a dependency that isn't reachable from the existing ones.
	@if ! $(PYTHON) -c "import pytest, alembic" 2>/dev/null; then \
		echo "$(YELLOW)Installing Python dependencies...$(NC)"; \
		$(PIP) install -q -r api/requirements-dev.txt; \
		$(PIP) install -q ruff black mypy bandit isort safety detect-secrets; \
		echo "$(GREEN)✓ Dependencies installed$(NC)"; \
	fi

test-backend: install-deps ## Run backend tests
	@echo "$(BLUE)Running backend tests...$(NC)"
	@echo "$(YELLOW)Linting with Ruff...$(NC)"
	@cd api && $(PYTHON) -m ruff check . --select E,F,W,C90,I,N --ignore E501 || true
	@echo "$(YELLOW)Format check with Black...$(NC)"
	@cd api && $(PYTHON) -m black --check --diff . || true
	@echo "$(YELLOW)Type check with MyPy...$(NC)"
	@cd api && $(PYTHON) -m mypy . --ignore-missing-imports --no-strict-optional || true
	@# pytest failures must fail the target (they used to be `|| true`, so `make test` and
	@# `make check-all` reported success over a red suite, and with no DATABASE_URL the whole
	@# api suite died at collection unnoticed). The env defaults mirror test_update.yml; ruff,
	@# black and mypy above stay advisory because `make lint` / `make type-check` enforce them.
	@echo "$(YELLOW)Running pytest (api tests)...$(NC)"
	@cd api && DATABASE_URL="$${DATABASE_URL:-postgresql://test:test@localhost/test}" RATE_LIMIT_BACKEND="$${RATE_LIMIT_BACKEND:-memory}" LLM_PROVIDER="$${LLM_PROVIDER:-ollama}" $(PYTHON) -m pytest -v --tb=short  # pragma: allowlist secret
	@echo "$(YELLOW)Running pytest (migration tests)...$(NC)"
	@cd scripts/migrations && DATABASE_URL="postgresql://test:test@localhost/test" $(PYTHON) -m pytest test_run_migrations.py -v --tb=short  # pragma: allowlist secret
	@echo "$(YELLOW)Testing API syntax and imports...$(NC)"
	@cd api && $(PYTHON) -c "import main; import config; print('✓ Core modules import successfully')"
	@cd api && $(PYTHON) -c "from routes import chat, scripture; print('✓ Route modules import successfully')"
	@cd api && $(PYTHON) -c "from providers import factory; print('✓ Provider modules import successfully')"
	@cd api && $(PYTHON) -c "from scripture import repository, search; print('✓ Scripture modules import successfully')"
	@echo "$(GREEN)✓ Backend tests complete$(NC)"

test-frontend: ## Run frontend tests
	@echo "$(BLUE)Running frontend tests...$(NC)"
	@echo "$(YELLOW)Linting...$(NC)"
	@cd frontend && npm run lint
	@echo "$(YELLOW)Type checking...$(NC)"
	@cd frontend && npx tsc --noEmit
	@echo "$(YELLOW)Building...$(NC)"
	@cd frontend && npm run build
	@echo "$(GREEN)✓ Frontend tests complete$(NC)"

test: backlog-check test-backend test-frontend ## Run all tests

backlog: ## Query the story backlog offline (BITB-313): make backlog ARGS="list --priority P0,P1" (default: list)
	@$(SCRIPT_PYTHON) scripts/backlog.py $(or $(ARGS),list)

backlog-changelog: ## Changelog derived from git history (BITB-313): make backlog-changelog ARGS="--limit 20"
	@$(SCRIPT_PYTHON) scripts/backlog.py changelog $(ARGS)

backlog-check: ## Validate every story file's front matter (BITB-313)
	@$(SCRIPT_PYTHON) scripts/backlog.py check

az-lint: ## Lint every az command against the real Azure CLI (BITB-374); needs az on PATH, ARGS="--skip-missing-extensions" to skip extension commands
	@$(SCRIPT_PYTHON) scripts/check_az_commands.py $(ARGS)

clean-worktrees: ## List stale git worktrees and whether each is safe to delete (BITB-377); dry run unless ARGS="--apply"
	@$(SCRIPT_PYTHON) scripts/clean_worktrees.py $(ARGS)

release-notes: ## Product release notes for a milestone (BITB-367): make release-notes ARGS="--milestone R1"
	@$(SCRIPT_PYTHON) scripts/release_notes.py notes $(or $(ARGS),--milestone R1)

test-makefile: ## Audit the Makefile itself: unit tests + doc freshness (no docker/cloud/network)
	@$(SCRIPT_PYTHON) -m unittest scripts.test_make_targets scripts.test_az_logs -v
	@$(SCRIPT_PYTHON) scripts/audit_make_targets.py --check

# BITB-274: catch-all for the scripts/ test family. Every scripts/test_*.py runs unless it is
# listed here, so a new test file needs no CI edit. Each exclusion needs a reason in
# docs/CONTRIBUTING.md (scripts/test_scripts_tests_guard.py enforces that).
#   test_openrouter_fallback.py : manual live script (exits without OPENROUTER_API_KEY and calls
#                                 the real API at import time), not a pytest module
#   test_make_targets.py        : red on main until BITB-325 / PR #1302 merges; remove this
#                                 exclusion then
SCRIPTS_TEST_EXCLUDE := scripts/test_openrouter_fallback.py scripts/test_make_targets.py
SCRIPTS_TEST_FILES := $(filter-out $(SCRIPTS_TEST_EXCLUDE),$(sort $(wildcard scripts/test_*.py)))

test-scripts: ## Run every scripts/test_*.py except documented exclusions (offline, BITB-274; needs api deps)
	@echo "$(BLUE)Running $(words $(SCRIPTS_TEST_FILES)) scripts test files...$(NC)"
	@DATABASE_URL="$${DATABASE_URL:-postgresql://test:test@localhost/test}" $(SCRIPT_PYTHON) -m pytest $(SCRIPTS_TEST_FILES) -q  # pragma: allowlist secret
	@echo "$(GREEN)✓ scripts tests complete$(NC)"

alembic-roundtrip: install-deps ## Run Alembic upgrade->check->downgrade->upgrade against $DATABASE_URL (BITB-004). MUTATES the target database -- local/CI only, NEVER point DATABASE_URL at prod.
	@echo "$(BLUE)Running Alembic migration roundtrip...$(NC)"
	@if [ -z "$$DATABASE_URL" ]; then \
		echo "$(YELLOW)Error: DATABASE_URL is not set$(NC)"; \
		echo "$(YELLOW)This target runs 'alembic downgrade base', which drops every$(NC)"; \
		echo "$(YELLOW)Alembic-managed table. Point it at a local/CI database only.$(NC)"; \
		exit 1; \
	fi
	@# Fail closed on a non-local host, mirroring the _SAFE_HOSTS allowlist in
	@# api/tests/test_alembic_migrations.py. Strips scheme, then userinfo, then
	@# port/path/query to leave the bare host. A `host=`/`hostaddr=` query parameter
	@# overrides the authority in libpq and asyncpg, so it is treated as a non-default host.
	@DB_HOST=$$(printf '%s' "$$DATABASE_URL" | sed -e 's|^[a-zA-Z0-9+.-]*://||' -e 's|^[^@/]*@||' -e 's|[:/?].*||'); \
	case "$$DATABASE_URL" in *host=*|*hostaddr=*) DB_HOST="$$DB_HOST (host= query override)" ;; esac; \
	case "$$DB_HOST" in \
		localhost|127.0.0.1|postgres|db) ;; \
		*) \
			if [ "$$ALEMBIC_TEST_ALLOW_HOST" != "1" ]; then \
				echo "$(YELLOW)Error: refusing to run against host '$$DB_HOST'$(NC)"; \
				echo "$(YELLOW)This target runs 'alembic downgrade base', which drops every$(NC)"; \
				echo "$(YELLOW)Alembic-managed table. Allowed hosts: localhost, 127.0.0.1,$(NC)"; \
				echo "$(YELLOW)postgres, db. Set ALEMBIC_TEST_ALLOW_HOST=1 to override for an$(NC)"; \
				echo "$(YELLOW)explicitly-approved non-default local/CI host.$(NC)"; \
				exit 1; \
			fi; \
			echo "$(YELLOW)⚠ ALEMBIC_TEST_ALLOW_HOST=1 -- running against non-default host '$$DB_HOST'$(NC)"; \
			;; \
	esac
	@echo "$(YELLOW)alembic upgrade head$(NC)"
	@cd api && $(PYTHON) -m alembic upgrade head
	@echo "$(YELLOW)alembic check$(NC)"
	@cd api && $(PYTHON) -m alembic check
	@echo "$(YELLOW)alembic downgrade base$(NC)"
	@cd api && $(PYTHON) -m alembic downgrade base
	@echo "$(YELLOW)alembic upgrade head$(NC)"
	@cd api && $(PYTHON) -m alembic upgrade head
	@echo "$(GREEN)✓ Alembic roundtrip complete$(NC)"

db-upgrade: install-deps ## Apply Alembic migrations to $DATABASE_URL (safe: upgrade only, no downgrade -- BITB-090)
	@echo "$(BLUE)Running alembic upgrade head...$(NC)"
	@cd api && $(PYTHON) -m alembic upgrade head
	@cd api && $(PYTHON) -m alembic current
	@echo "$(GREEN)✓ Database schema is up to date$(NC)"

# ==================== Android ====================

android-test: ## Run Android unit tests (requires JDK 17)
	@echo "$(BLUE)Running Android unit tests...$(NC)"
	@cd android && ./gradlew testDebugUnitTest --no-daemon
	@echo "$(GREEN)✓ Android unit tests complete$(NC)"

# There is no `testDebugCompose` Gradle task: the Compose tier is testDebugUnitTest with the
# *ComposeTest exclusion lifted (-PcomposeTestsOnly) and a class filter, exactly as
# .github/workflows/android-compose-tests.yml runs it.
android-test-compose: ## Run Android Compose UI tests via Robolectric — separate from android-test (requires JDK 17)
	@echo "$(BLUE)Running Android Compose UI tests...$(NC)"
	@cd android && ./gradlew :app:testDebugUnitTest -PcomposeTestsOnly --tests "*ComposeTest" --no-daemon
	@echo "$(GREEN)✓ Android Compose UI tests complete$(NC)"
	@echo "$(YELLOW)Report: android/app/build/reports/tests/testDebugUnitTest/index.html$(NC)"

android-build: ## Build Android debug APK pointing at local dev backend (requires JDK 17)
	@echo "$(BLUE)Building Android debug APK (local backend: http://10.0.2.2:8000/)...$(NC)"
	@cd android && ./gradlew assembleDebug --no-daemon
	@echo "$(GREEN)✓ Android debug APK: android/app/build/outputs/apk/debug/app-debug.apk$(NC)"

android-build-prod: ## Build Android debug APK pointing at the production backend (requires JDK 17)
	@echo "$(BLUE)Building Android debug APK (prod backend)...$(NC)"
	@cd android && ./gradlew assembleDebug --no-daemon \
		-PbaseUrl=https://api.voxquieta.org/
	@echo "$(GREEN)✓ Android prod APK: android/app/build/outputs/apk/debug/app-debug.apk$(NC)"

android-lint: ## Run Android lint checks
	@echo "$(BLUE)Running Android lint...$(NC)"
	@cd android && ./gradlew lintDebug --no-daemon
	@echo "$(GREEN)✓ Android lint report: android/app/build/reports/lint-results-debug.html$(NC)"

android-clean: ## Clean Android build artifacts
	@echo "$(BLUE)Cleaning Android build artifacts...$(NC)"
	@cd android && ./gradlew clean --no-daemon
	@echo "$(GREEN)✓ Android build artifacts cleaned$(NC)"

android-security-check: ## Run OWASP dependency vulnerability scan (uses CLI, not Gradle plugin)
	@echo "$(BLUE)Running OWASP dependency vulnerability scan...$(NC)"
	@echo "$(YELLOW)⚠ Requires dependency-check CLI: https://dependency-check.github.io/DependencyCheck/$(NC)"
	@mkdir -p android/app/build/reports
	@cd android && ./gradlew :app:dependencies --configuration releaseRuntimeClasspath --no-daemon
	@dependency-check.sh \
		--scan "$$HOME/.gradle/caches/modules-2/files-2.1/" \
		--format HTML \
		--out android/app/build/reports \
		--project "VoxQuietaApp" \
		--failOnCVSS 7 \
		--suppression android/dependency-check-suppressions.xml
	@echo "$(GREEN)✓ OWASP scan complete. Report: android/app/build/reports/dependency-check-report.html$(NC)"

# ==================== iOS ====================

ios-test: ## Run the iOS no-verse-regex guard and VoxQuietaCore Swift tests (requires a Swift toolchain)
	@echo "$(BLUE)Running iOS no-verse-regex guard...$(NC)"
	@bash scripts/check_ios_no_verse_regex.sh --self-test
	@bash scripts/check_ios_no_verse_regex.sh
	@echo "$(BLUE)Running VoxQuietaCore Swift tests...$(NC)"
	@cd ios/VoxQuietaCore && swift test
	@echo "$(GREEN)✓ iOS core tests complete$(NC)"

IOS_FAMILY ?= iphone

ios-app-test: ## Generate the Xcode project (XcodeGen) and run the iOS app unit tests on a simulator (macOS, Xcode 16+, brew install xcodegen); make ios-app-test IOS_FAMILY=ipad runs them on an iPad simulator
	@echo "$(BLUE)Running iOS no-verse-regex guard...$(NC)"
	@bash scripts/check_ios_no_verse_regex.sh --self-test
	@bash scripts/check_ios_no_verse_regex.sh
	@python3 scripts/generate_ios_whats_new.py
	@echo "$(BLUE)Generating ios/VoxQuieta.xcodeproj...$(NC)"
	@cd ios && xcodegen generate
	@echo "$(BLUE)Running VoxQuieta app unit tests...$(NC)"
	@udid="$$(bash scripts/ios_pick_simulator.sh $(IOS_FAMILY))" && \
		cd ios && xcodebuild test -project VoxQuieta.xcodeproj -scheme VoxQuieta \
		-destination "platform=iOS Simulator,id=$$udid" \
		-derivedDataPath build/DerivedData CODE_SIGNING_ALLOWED=NO
	@echo "$(GREEN)✓ iOS app tests complete$(NC)"

test-functional: install-deps ## Run functional tests against the backend API (requires BACKEND_API_URL)
	@echo "$(BLUE)Running functional tests against backend API...$(NC)"
	@cd api && $(PYTHON) -m pytest tests/functional/ -m functional -v --tb=short
	@echo "$(GREEN)✓ Functional tests complete$(NC)"

# ==================== E2e and Functional tests ====================

test-functional-local: install-deps ## Run functional tests against local backend API (localhost:8000)
	@echo "$(BLUE)Running functional tests against local API...$(NC)"
	@cd api && BACKEND_API_URL=http://localhost:8000 $(PYTHON) -m pytest tests/functional/ -m functional -v --tb=short
	@echo "$(GREEN)✓ Local functional tests complete$(NC)"

test-e2e: install-deps ## Run e2e tests simulating real users via the frontend URL
	@echo "$(BLUE)Running e2e tests against production frontend...$(NC)"
	@cd api && $(PYTHON) -m pytest tests/e2e/ -m e2e -v --tb=short
	@echo "$(GREEN)✓ E2E tests complete$(NC)"

test-e2e-local: install-deps ## Run e2e tests against local frontend (localhost:3000)
	@echo "$(BLUE)Running e2e tests against local frontend...$(NC)"
	@cd api && FRONTEND_URL=http://localhost:3000 $(PYTHON) -m pytest tests/e2e/ -m e2e -v --tb=short
	@echo "$(GREEN)✓ Local e2e tests complete$(NC)"

# ==================== Golden Set Testing ====================

follow-up-eval: install-deps ## Run the follow-up chip golden set against a live backend (BITB-182). Usage: make follow-up-eval ARGS="--language it --base-url http://localhost:8000"
	@$(PYTHON) scripts/run_follow_up_eval.py $(ARGS)

follow-up-checklist: install-deps ## Print the manual on-device follow-up chip checklist (BITB-182, offline)
	@$(PYTHON) scripts/run_follow_up_eval.py --checklist $(ARGS)

golden-test: install-deps ## Run golden set tests (mock mode, CI-safe)
	@echo "$(BLUE)Running golden set tests (mock mode)...$(NC)"
	@# Settings() refuses the placeholder DATABASE_URL at import, so mock mode needs *a* value (never connected to).
	@cd api && DATABASE_URL="$${DATABASE_URL:-postgresql://test:test@localhost/test}" $(PYTHON) -m pytest tests/test_golden_set.py -v -m golden_set  # pragma: allowlist secret
	@echo "$(GREEN)✓ Golden set tests complete$(NC)"

golden-live: install-deps ## Run the interpretation golden cases against a running API (manual; BASE_URL=http://localhost:8000 CATEGORY=interpretation)
	@echo "$(BLUE)Running golden set against $(or $(BASE_URL),http://localhost:8000) (live)...$(NC)"
	@$(PYTHON) scripts/run_golden_set.py --base-url "$${BASE_URL:-http://localhost:8000}" --category "$${CATEGORY:-interpretation}" $(ARGS)
	@echo "$(GREEN)✓ Live golden set run complete$(NC)"

# BITB-322: no default CLASSIFIER on purpose -- a bare `make safety-golden-set` must never fire a
# paid classifier API. Use `ARGS="--dry-run"` for the free offline dataset check. Live scoring of the
# 11-language set is owner-run via the Safety Golden Set workflow (workflow_dispatch, never on PRs).
safety-golden-set: install-deps ## Score ONE moderation classifier on the 11-language safety golden set (BITB-322; PAID API, owner-run). Usage: make safety-golden-set CLASSIFIER=openai_moderation|llama_guard|azure [ARGS="--dry-run|--languages ko,hi|..."]
	@test -n "$(CLASSIFIER)" || { echo "ERROR: CLASSIFIER is required (openai_moderation | llama_guard | azure), e.g. make safety-golden-set CLASSIFIER=openai_moderation ARGS=--dry-run"; exit 2; }
	@echo "$(BLUE)Safety golden set against $(CLASSIFIER) (single classifier, live)...$(NC)"
	@$(PYTHON) scripts/run_safety_golden_set.py --classifier "$(CLASSIFIER)" $(ARGS)

check-all: lint type-check security test validate-env ## Run all checks (pre-push validation)
	@echo "$(GREEN)✓ All checks passed!$(NC)"

pre-commit: install-hooks ## Run pre-commit on all files
	@# BITB-158: pre-commit run --all-files only needs the pre-commit binary
	@# itself installed (install-hooks), not the application's full dependency
	@# graph (install-deps pulls api/requirements-dev.txt -> requirements.txt,
	@# including lingua-language-detector, which is unsatisfiable on a
	@# KubeOpenCode dev-image pod). On a KubeOpenCode dev-image pod
	@# (k8s/kubeopencode/dev-image/), PRE_COMMIT_HOME is set directly to a
	@# pre-warmed cache baked into the image at /opt/pre-commit-seed -- no
	@# seeding step needed here; on a normal laptop or CI runner that ENV var
	@# is unset and pre-commit uses its own default cache location.
	@echo "$(BLUE)Running pre-commit hooks on all files...$(NC)"
	@$(VENV_DIR)/bin/pre-commit run --all-files
	@echo "$(GREEN)✓ Pre-commit checks complete$(NC)"

# ==================== OpenAPI Parity Artifact (BITB-261) ====================
# Single source of truth: api/main.py:app (route + schema metadata)
# Generated artifact: docs/parity/openapi.json (committed) → parity-ci.yml gate
# Policy record: docs/parity/README.md

parity-export: ## Export the FastAPI app's OpenAPI contract to docs/parity/openapi.json (offline)
	@echo "$(BLUE)Exporting OpenAPI contract artifact...$(NC)"
	@$(SCRIPT_PYTHON) scripts/export_openapi.py
	@echo "$(GREEN)✓ docs/parity/openapi.json regenerated$(NC)"

parity-check: ## Verify the committed OpenAPI artifact matches the app (stale = fail)
	@$(SCRIPT_PYTHON) scripts/export_openapi.py --check
	@echo "$(GREEN)✓ OpenAPI artifact is up to date$(NC)"

# ==================== Parity Registry (BITB-262) ====================
# Single source of truth: docs/parity/registry.yaml (validated against
# tools/parity-graph/registry.schema.json; evidence paths existence-checked;
# strings cross-check pinned to android-ci's translation-validation job).
# Derived artifacts: docs/parity/graph.json + docs/parity/landscape.md (committed)
# → parity-ci.yml registry job. Regenerate with:
#   python tools/parity-graph/analyze.py && python tools/parity-graph/render.py

parity-registry-check: ## Validate registry.yaml + freshness-check graph.json & landscape.md
	@$(SCRIPT_PYTHON) tools/parity-graph/analyze.py --check
	@$(SCRIPT_PYTHON) tools/parity-graph/render.py --check
	@echo "$(GREEN)✓ Parity registry, graph.json and landscape.md are valid and fresh$(NC)"

# ==================== OpenCode Agent Config (BITB-123) ====================
# Single source of truth: .opencode/agents/*.md
# Generated artifact: opencode.json (committed) → ConfigMap opencode-config

# Generate into a temp file and rename: `> opencode.json` truncated the committed artifact
# before the generator ran, so any generator failure left it empty.
gen-opencode-config: ## Generate opencode.json from .opencode/agents/*.md
	@echo "$(BLUE)Generating opencode.json from agent definitions...$(NC)"
	@TMP=$$(mktemp opencode.json.XXXXXX) && trap 'rm -f "$$TMP"' EXIT && \
	$(SCRIPT_PYTHON) scripts/generate-opencode-config.py > "$$TMP" && \
	chmod 644 "$$TMP" && mv "$$TMP" opencode.json
	@echo "$(GREEN)✓ opencode.json generated$(NC)"

verify-opencode-config: gen-opencode-config ## Verify generated opencode.json
	@$(PYTHON_VERSION) -m json.tool opencode.json > /dev/null
	@echo "$(GREEN)✓ opencode.json is valid JSON$(NC)"
	@COUNT=$$($(PYTHON_VERSION) -c "import json; B={'build','plan','general','explore','compaction','title','summary'}; d=json.load(open('opencode.json')); print(len([k for k in d['agent'] if k not in B]))"); \
	if [ "$$COUNT" = "12" ]; then echo "$(GREEN)✓ All 12 agents present$(NC)"; else echo "$(YELLOW)Expected 12 agents, got $$COUNT$(NC)"; exit 1; fi
	@# BITB-123 regression guard: fallback routing must not silently vanish again.
	@$(PYTHON_VERSION) -c "import json,sys; d=json.load(open('opencode.json')); \
	missing=[k for k,v in d['agent'].items() if not v.get('fallback_models')]; \
	sys.exit('Agents missing fallback_models: %s' % missing) if missing else None"
	@echo "$(GREEN)✓ Every agent has fallback_models$(NC)"
	@$(PYTHON_VERSION) -c "import json,sys; d=json.load(open('opencode.json')); \
	p=d.get('plugin') or []; \
	sys.exit('runtime-fallback plugin missing: fallback_models would be inert') \
	if not any('opencode-runtime-fallback' in str(e) for e in p) else None"
	@echo "$(GREEN)✓ Runtime-fallback plugin configured$(NC)"

test-opencode-config-live: ## Live-load gate: boot a scratch opencode on the committed config (BITB-280)
	@echo "$(BLUE)Running the live opencode config gate (normal mode)...$(NC)"
	@$(SCRIPT_PYTHON) scripts/test-opencode-config-live.py

test-opencode-config-live-selftest: ## Prove the gate catches the 18:51 plugin-load bug class (BITB-280)
	@echo "$(BLUE)Running the live opencode config gate (self-test mode)...$(NC)"
	@$(SCRIPT_PYTHON) scripts/test-opencode-config-live.py --self-test

# BITB-269/T-1254PLG: the pod's shared checkout must be fast-forwarded in
# lockstep with the config — the config loads the task-reliability plugin via
# file:///workspace/repo/..., and a stale checkout made that entry load the
# OLD plugin (live "Plugin export is not a function" failure, 2026-11-08).
# Runs BEFORE the ConfigMap update: if the workspace sync (or the in-pod
# plugin pre-flight tests) fails, nothing is synced. Merge the PR first.
sync-opencode-configmap: verify-opencode-config sync-opencode-workspace ## Update KubeOpenCode ConfigMap + pod checkout from local opencode.json (manual)
	@echo "$(BLUE)Syncing ConfigMap opencode-config...$(NC)"
	@kubectl create configmap opencode-config \
		--from-file=opencode.json=opencode.json \
		-n kubeopencode-system \
		--dry-run=client -o yaml | kubectl apply -f -
	@echo "$(GREEN)✓ ConfigMap updated$(NC)"
	@echo "$(YELLOW)Next: kubectl -n kubeopencode-system delete pod <agent-pod> — then check the runtime log for plugin load errors (see k8s/kubeopencode/README.md)$(NC)"

sync-opencode-workspace: ## Fast-forward the pod's shared checkout so file:// plugins load merged code (manual, BITB-269)
	@bash scripts/sync-opencode-workspace.sh

test-opencode-plugin: ## Run the task-reliability plugin unit tests (node 22+ type-stripping, BITB-269)
	@node --experimental-strip-types --test .opencode/lib/task-reliability.test.ts .opencode/lib/task-reliability-v2.test.ts

test-kubeopencode-netpol: ## Static checks on the strict-tier NetworkPolicies (no cluster needed)
	@$(SCRIPT_PYTHON) -m pytest scripts/test_kubeopencode_netpol.py -q

verify-kubeopencode-netpol: ## Verify strict-tier NetworkPolicies against the LIVE cluster (BITB-152)
	@echo "$(BLUE)Verifying KubeOpenCode strict-tier NetworkPolicies...$(NC)"
	@bash scripts/verify-kubeopencode-netpol.sh

verify-llama-egress: ## Live check: agent pods reach the llama.cpp provider via agent-egress-llama (BITB-362; pre-merge runbook in k8s/kubeopencode/README.md)
	@echo "$(BLUE)Verifying the llama.cpp egress allow (agent tier)...$(NC)"
	@bash scripts/verify-kubeopencode-netpol.sh --llama-only

test-cluster-triage: ## Static checks on the cluster triage tooling (no cluster needed)
	@$(SCRIPT_PYTHON) -m pytest scripts/test_cluster_triage.py -q

collect-k8s-diagnostics: ## Collect cluster state for incident triage (usage: NAMESPACE=ns POD_IP=10.42.0.9)
	@bash scripts/collect-k8s-diagnostics.sh \
		$${NAMESPACE:+--namespace "$$NAMESPACE"} \
		$${POD_IP:+--pod-ip "$$POD_IP"}

test-dns-watchdog: ## Static checks on the CoreDNS watchdog RBAC/script/deployment (no cluster needed, BITB-159)
	@$(SCRIPT_PYTHON) -m pytest scripts/test_dns_watchdog.py -q

deploy-dns-watchdog: ## Deploy the CoreDNS watchdog to the LIVE cluster (BITB-159)
	@echo "$(BLUE)Deploying CoreDNS watchdog...$(NC)"
	@kubectl apply -f k8s/dns-watchdog/serviceaccount-watchdog.yaml \
		-f k8s/dns-watchdog/role-watchdog.yaml -f k8s/dns-watchdog/rolebinding-watchdog.yaml \
		-f k8s/dns-watchdog/configmap-watchdog.yaml -f k8s/dns-watchdog/deployment.yaml
	@echo "$(GREEN)✓ dns-watchdog deployed$(NC)"

lint-kubeopencode-dev-image: ## Lint the dev-toolchain agent Dockerfile (BITB-158)
	@echo "$(BLUE)Linting k8s/kubeopencode/dev-image/Dockerfile...$(NC)"
	@docker run --rm -i hadolint/hadolint:v2.12.0 hadolint --ignore DL3008 --ignore DL3018 - \
		< k8s/kubeopencode/dev-image/Dockerfile
	@echo "$(GREEN)✓ Dockerfile lint complete$(NC)"

build-kubeopencode-dev-image: ## Build the dev-toolchain agent image (BITB-158). Usage: make build-kubeopencode-dev-image TAG=kubeopencode-agent-dev:local
	@echo "$(BLUE)Building KubeOpenCode dev-toolchain image...$(NC)"
	@docker build -f k8s/kubeopencode/dev-image/Dockerfile -t "$${TAG:-kubeopencode-agent-dev:local}" .
	@echo "$(GREEN)✓ Image built: $${TAG:-kubeopencode-agent-dev:local}$(NC)"

validate-env: install-deps ## Validate env vars between docker-compose and Terraform
	@echo "$(BLUE)Validating environment variable consistency...$(NC)"
	@$(PYTHON) scripts/validate-env.py
	@echo "$(GREEN)✓ Environment validation complete$(NC)"

validate-env-strict: install-deps ## Validate env vars (strict mode - warnings are errors)
	@echo "$(BLUE)Validating environment variables (strict mode)...$(NC)"
	@$(PYTHON) scripts/validate-env.py --strict
	@echo "$(GREEN)✓ Environment validation complete$(NC)"

export-blocked-samples: install-deps ## Export captured blocked-message samples (read-only). Usage: make export-blocked-samples ARGS="--format csv --since 2026-05-01". Requires DATABASE_URL.
	@$(PYTHON) scripts/export_blocked_samples.py $(ARGS)

export-feedback: install-deps ## Export feedback / contact-form rows WITH text while it exists (read-only). Usage: make export-feedback ARGS="--message-id <uuid>" or ARGS="--contacts --id 12". Requires DATABASE_URL; see docs/HOW-TO-EXPORT-FEEDBACK.md.
	@$(PYTHON) scripts/export_feedback.py $(ARGS)

clean: ## Clean build artifacts and caches
	@echo "$(BLUE)Cleaning build artifacts...$(NC)"
	@find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	@find . -type f -name "*.pyc" -delete 2>/dev/null || true
	@find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	@find . -type d -name ".ruff_cache" -exec rm -rf {} + 2>/dev/null || true
	@find . -type d -name ".mypy_cache" -exec rm -rf {} + 2>/dev/null || true
	@if [ -d "frontend/.next" ]; then sudo -n rm -rf frontend/.next 2>/dev/null || rm -rf frontend/.next; fi
	@if [ -d "frontend/node_modules" ]; then sudo -n rm -rf frontend/node_modules 2>/dev/null || rm -rf frontend/node_modules; fi
	@echo "$(GREEN)✓ Cleanup complete$(NC)"

clean-all: clean ## Clean everything including virtual environment
	@echo "$(BLUE)Removing virtual environment...$(NC)"
	@rm -rf $(VENV)
	@echo "$(GREEN)✓ Full cleanup complete$(NC)"

fix-permissions: ## Fix ownership of Docker-created files
	@echo "$(BLUE)Fixing file permissions...$(NC)"
	@if [ -d "frontend/node_modules" ]; then \
		echo "$(YELLOW)Fixing frontend/node_modules ownership...$(NC)"; \
		sudo chown -R $$(whoami):$$(whoami) frontend/node_modules; \
	fi
	@if [ -d "frontend/.next" ]; then \
		echo "$(YELLOW)Fixing frontend/.next ownership...$(NC)"; \
		sudo chown -R $$(whoami):$$(whoami) frontend/.next; \
	fi
	@echo "$(GREEN)✓ Permissions fixed$(NC)"

update-baseline: install-deps ## Update secrets baseline
	@echo "$(BLUE)Updating secrets baseline...$(NC)"
	@# detect-secrets >= 1.0 has no `scan --update`; `scan --baseline FILE` is the in-place update.
	@$(VENV_DIR)/bin/detect-secrets scan --baseline .secrets.baseline
	@echo "$(GREEN)✓ Baseline updated$(NC)"

# ==================== Docker Commands ====================
#
# Run modes (see docs/LOCAL_DEVELOPMENT.md for the full matrix):
#   docker-up                fully local: Ollama + local Postgres      (.env.local)
#   docker-up-dev            second local stack on shifted ports       (.env.dev)
#   docker-up-local-prod     local containers -> PROD DB + cloud LLMs  (.env.production)
#   docker-up-local-prod-acr-be  prod backend image from ACR + local frontend

# Auto-create env files from their committed templates on first run.
.env.local:
	@echo "$(YELLOW).env.local not found — creating from .env.local.example$(NC)"
	@cp .env.local.example .env.local

.env.dev:
	@echo "$(YELLOW).env.dev not found — creating from .env.dev.example$(NC)"
	@cp .env.dev.example .env.dev

# .env.production holds real secrets, so it is never auto-created.
check-env-production:
	@if [ ! -f .env.production ]; then \
		echo "$(YELLOW)Error: .env.production not found$(NC)"; \
		echo "$(YELLOW)Create it from the template and fill in the secrets:$(NC)"; \
		echo "  cp .env.production.example .env.production"; \
		exit 1; \
	fi

docker-up: .env.local ## Start services (local development, CPU mode)
	@echo "$(BLUE)Starting services in local development mode (CPU)...$(NC)"
	@docker compose --env-file .env.local up -d
	@echo "$(GREEN)✓ Services started$(NC)"
	@echo "$(YELLOW)Frontend: http://localhost:3000$(NC)"
	@echo "$(YELLOW)API: http://localhost:8000$(NC)"
	@echo "$(YELLOW)API Docs: http://localhost:8000/docs$(NC)"
	@echo "$(YELLOW)First run: db-init loads Bible data + embeddings (follow with 'docker compose logs -f db-init')$(NC)"

docker-up-gpu: .env.local ## Start services (local development, GPU mode)
	@echo "$(BLUE)Starting services in local development mode (GPU)...$(NC)"
	@docker compose --env-file .env.local -f docker-compose.yml -f docker-compose.gpu.yml up -d
	@echo "$(GREEN)✓ Services started$(NC)"
	@echo "$(YELLOW)Frontend: http://localhost:3000$(NC)"
	@echo "$(YELLOW)API: http://localhost:8000$(NC)"
	@echo "$(YELLOW)API Docs: http://localhost:8000/docs$(NC)"

# ==================== Local against PROD DB + cloud LLMs ====================
# Local containers wired to the production database and cloud LLM providers
# (OpenRouter chat + Azure OpenAI embeddings). Requires .env.production and
# your IP on the Azure PG firewall (make az-pg-add-ip).

LOCAL_PROD_PROJECT := getinspired-local-prod

# These stacks run the frontend and API locally — .env.production should point
# NEXT_PUBLIC_API_URL at http://localhost:8000. If it's left pointing at a real
# deployed backend, the frontend silently bypasses the local API entirely
# (including the TURNSTILE_ENABLED=false pin below), and things like a stale
# production Turnstile site key start rejecting requests from localhost.
check-local-api-url: check-env-production
	@API_URL=$$(grep -E '^NEXT_PUBLIC_API_URL=' .env.production | tail -1 | cut -d= -f2-); \
	API_URL=$${API_URL#[\"\']}; API_URL=$${API_URL%[\"\']}; \
	if [ -n "$$API_URL" ] && ! echo "$$API_URL" | grep -qE '^https?://localhost(:[0-9]+)?/?$$'; then \
		echo "$(YELLOW)⚠ .env.production NEXT_PUBLIC_API_URL=$$API_URL$(NC)"; \
		echo "$(YELLOW)  This stack expects http://localhost:8000 — the frontend will bypass your local API and talk to that host instead.$(NC)"; \
	fi

docker-up-local-prod: check-local-api-url ## Start local stack against prod DB + cloud LLMs (cached images)
	@echo "$(BLUE)Starting local stack against PROD DB + cloud LLMs...$(NC)"
	@docker compose -p $(LOCAL_PROD_PROJECT) --env-file .env.production -f docker-compose.local-prod.yml up -d
	@echo "$(GREEN)✓ Services started$(NC)"
	@echo "$(YELLOW)Frontend: http://localhost:3000$(NC)"
	@echo "$(YELLOW)API: http://localhost:8000 (docs: /docs)$(NC)"
	@echo "$(YELLOW)⚠ This stack talks to the REAL production database$(NC)"

docker-up-local-prod-build: check-local-api-url ## Same as docker-up-local-prod but rebuild images from source
	@echo "$(BLUE)Rebuilding and starting local stack against PROD DB + cloud LLMs...$(NC)"
	@docker compose -p $(LOCAL_PROD_PROJECT) --env-file .env.production -f docker-compose.local-prod.yml up -d --build
	@echo "$(GREEN)✓ Services rebuilt and started$(NC)"
	@echo "$(YELLOW)⚠ This stack talks to the REAL production database$(NC)"

docker-up-local-prod-acr-be: check-local-api-url ## Prod backend image from ACR + local frontend (usage: TAG=abc1234, default latest)
	@echo "$(BLUE)Starting ACR backend ($${TAG:-latest}) + local frontend...$(NC)"
	@echo "$(YELLOW)Note: requires 'az acr login --name <ACR_NAME>' beforehand$(NC)"
	@TAG="$$TAG" docker compose -p $(LOCAL_PROD_PROJECT) --env-file .env.production -f docker-compose.local-prod-acr-be.yml up -d
	@echo "$(GREEN)✓ Services started$(NC)"
	@echo "$(YELLOW)⚠ This stack talks to the REAL production database$(NC)"

docker-down-local-prod: ## Stop the local-prod stack (both variants)
	@echo "$(BLUE)Stopping local-prod services...$(NC)"
	@docker compose -p $(LOCAL_PROD_PROJECT) -f docker-compose.local-prod.yml down --remove-orphans
	@echo "$(GREEN)✓ Local-prod services stopped$(NC)"

docker-logs-local-prod: ## Tail local-prod stack logs
	@docker compose -p $(LOCAL_PROD_PROJECT) -f docker-compose.local-prod.yml logs -f

docker-restart-local-prod-api: ## Restart the local-prod API only
	@docker compose -p $(LOCAL_PROD_PROJECT) -f docker-compose.local-prod.yml restart api

docker-up-prod: check-env-production ## Start full stack with prod env (legacy self-hosted mode, CPU)
	@echo "$(BLUE)Starting services in production mode (CPU)...$(NC)"
	@docker compose --env-file .env.production up -d --build
	@echo "$(GREEN)✓ Services started in production mode$(NC)"
	@echo "$(YELLOW)Frontend: https://voxquieta.org$(NC)"
	@echo "$(YELLOW)API: https://voxquieta.org/api$(NC)"
	@echo "$(YELLOW)Note: Ensure Cloudflare Tunnel is running$(NC)"

docker-up-prod-gpu: check-env-production ## Start full stack with prod env (legacy self-hosted mode, GPU)
	@echo "$(BLUE)Starting services in production mode (GPU)...$(NC)"
	@docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
	@echo "$(GREEN)✓ Services started in production mode$(NC)"
	@echo "$(YELLOW)Frontend: https://voxquieta.org$(NC)"
	@echo "$(YELLOW)API: https://voxquieta.org/api$(NC)"
	@echo "$(YELLOW)Note: Ensure Cloudflare Tunnel is running$(NC)"

docker-up-dev: .env.dev ## Start services (dev mode, safe alongside prod)
	@echo "$(BLUE)Starting services in dev mode...$(NC)"
	@# The dev stack shares the ollama_data volume with prod (external volume);
	@# create it if no prod stack ever did, so a fresh machine also works.
	@docker volume inspect ollama_data >/dev/null 2>&1 || docker volume create ollama_data >/dev/null
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml up -d
	@echo "$(GREEN)✓ Dev services started$(NC)"
	@echo "$(YELLOW)Frontend: http://localhost:3001$(NC)"
	@echo "$(YELLOW)API: http://localhost:8001$(NC)"
	@echo "$(YELLOW)API Docs: http://localhost:8001/docs$(NC)"
	@echo "$(YELLOW)Postgres: localhost:5433$(NC)"
	@echo "$(YELLOW)Ollama: localhost:11435$(NC)"

docker-up-dev-gpu: .env.dev ## Start dev services with NVIDIA GPU for Ollama
	@echo "$(BLUE)Starting services in dev mode (GPU)...$(NC)"
	@docker volume inspect ollama_data >/dev/null 2>&1 || docker volume create ollama_data >/dev/null
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml -f docker-compose.gpu.yml up -d
	@echo "$(GREEN)✓ Dev services started (GPU)$(NC)"

docker-down-dev: ## Stop dev services
	@echo "$(BLUE)Stopping dev services...$(NC)"
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml down
	@echo "$(GREEN)✓ Dev services stopped$(NC)"

docker-logs-dev: ## View dev services logs
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml logs -f

docker-restart-dev: ## Restart all dev services
	@echo "$(BLUE)Restarting dev services...$(NC)"
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml restart
	@echo "$(GREEN)✓ Dev services restarted$(NC)"

docker-restart-dev-api: ## Restart dev API only
	@echo "$(BLUE)Restarting dev API...$(NC)"
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml restart api
	@echo "$(GREEN)✓ Dev API restarted$(NC)"

docker-restart-dev-frontend: ## Restart dev frontend only
	@echo "$(BLUE)Restarting dev frontend...$(NC)"
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml restart frontend
	@echo "$(GREEN)✓ Dev frontend restarted$(NC)"

docker-reinit-dev-db: ## Reinitialize dev database (recreate db-init)
	@echo "$(BLUE)Reinitializing dev database...$(NC)"
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml rm -sf db-init
	@docker compose -p getinspired-dev --env-file .env.dev -f docker-compose.dev.yml up -d db-init
	@echo "$(GREEN)✓ Database initialization started$(NC)"
	@echo "$(YELLOW)Check logs: make docker-logs-dev-init$(NC)"

docker-logs-dev-init: ## View dev db-init logs
	@docker logs -f getinspired-dev-db-init-1

docker-restart: ## Restart all services
	@echo "$(BLUE)Restarting services...$(NC)"
	@docker compose restart
	@echo "$(GREEN)✓ Services restarted$(NC)"

docker-restart-frontend: ## Restart frontend only
	@echo "$(BLUE)Restarting frontend...$(NC)"
	@docker compose restart frontend
	@echo "$(GREEN)✓ Frontend restarted$(NC)"

docker-restart-api: ## Restart API only
	@echo "$(BLUE)Restarting API...$(NC)"
	@docker compose restart api
	@echo "$(GREEN)✓ API restarted$(NC)"

docker-down: ## Stop Docker Compose services
	@echo "$(BLUE)Stopping services...$(NC)"
	@docker compose down
	@echo "$(GREEN)✓ Services stopped$(NC)"

docker-logs: ## View Docker Compose logs
	@docker compose logs -f

docker-build: ## Build Docker images
	@echo "$(BLUE)Building Docker images...$(NC)"
	@docker compose build
	@echo "$(GREEN)✓ Images built$(NC)"

docker-test: ## Run tests in Docker
	@echo "$(BLUE)Running tests in Docker...$(NC)"
	@docker compose build api frontend
	@docker compose run --rm api pytest -v
	@echo "$(GREEN)✓ Docker tests complete$(NC)"

# Compose names the default project after the checkout directory (lower-cased, anything
# outside [a-z0-9_-] dropped), so the volume is <dir>_postgres_data, not a fixed string --
# a worktree or renamed clone would otherwise "reset" a volume that does not exist.
COMPOSE_PROJECT := $(or $(COMPOSE_PROJECT_NAME),$(shell basename "$(CURDIR)" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-'))

docker-reset-db: ## Reset database (removes volume and reinitializes)
	@echo "$(BLUE)Resetting database...$(NC)"
	@echo "$(YELLOW)Stopping services...$(NC)"
	@docker compose down
	@echo "$(YELLOW)Removing database volume $(COMPOSE_PROJECT)_postgres_data...$(NC)"
	@docker volume rm $(COMPOSE_PROJECT)_postgres_data 2>/dev/null || echo "$(YELLOW)Volume not found or already removed$(NC)"
	@echo "$(GREEN)✓ Database reset complete$(NC)"
	@echo "$(YELLOW)Run 'make docker-up' or 'make docker-up-gpu' to start fresh$(NC)"

# The dev compose file declares the volume as postgres_data_dev (it must differ from prod's).
docker-reset-db-dev: ## Reset dev database (removes volume and reinitializes)
	@echo "$(BLUE)Resetting dev database...$(NC)"
	@docker compose -p getinspired-dev -f docker-compose.dev.yml down
	@docker volume rm getinspired-dev_postgres_data_dev 2>/dev/null || echo "$(YELLOW)Volume not found$(NC)"
	@echo "$(GREEN)✓ Dev database reset complete$(NC)"

functional-test: ## Run functional tests (requires running services)
	@echo "$(BLUE)Running functional tests...$(NC)"
	@echo "$(YELLOW)Testing API health...$(NC)"
	@curl -sf http://localhost:8000/health/live > /dev/null && echo "$(GREEN)✓ API health check passed$(NC)" || (echo "$(YELLOW)API not running, skipping$(NC)" && exit 0)
	@echo "$(YELLOW)Testing embedding dimension consistency...$(NC)"
	@docker compose exec -T postgres psql -U bible -d bibledb -t -c \
		"SELECT CASE WHEN COUNT(*) = 0 THEN 'No embeddings yet' \
		 WHEN COUNT(DISTINCT vector_dims(embedding)) = 1 THEN '✓ All embeddings have consistent dimensions: ' || MAX(vector_dims(embedding))::text \
		 ELSE '✗ ERROR: Mixed embedding dimensions found!' END FROM verses WHERE embedding IS NOT NULL;" \
		2>/dev/null || echo "$(YELLOW)Database not accessible$(NC)"
	@echo "$(YELLOW)Testing translation table...$(NC)"
	@docker compose exec -T postgres psql -U bible -d bibledb -t -c \
		"SELECT '✓ Translations: ' || COUNT(*) || ' configured' FROM translations;" \
		2>/dev/null || echo "$(YELLOW)Database not accessible$(NC)"
	@echo "$(YELLOW)Testing verse counts by translation...$(NC)"
	@docker compose exec -T postgres psql -U bible -d bibledb -t -c \
		"SELECT translation || ': ' || COUNT(*) || ' verses' FROM verses GROUP BY translation ORDER BY translation;" \
		2>/dev/null || echo "$(YELLOW)Database not accessible$(NC)"
	@echo "$(GREEN)✓ Functional tests complete$(NC)"

functional-test-dev: ## Run functional tests on dev environment
	@echo "$(BLUE)Running functional tests on dev...$(NC)"
	@echo "$(YELLOW)Testing API health...$(NC)"
	@curl -sf http://localhost:8001/health/live > /dev/null && echo "$(GREEN)✓ API health check passed$(NC)" || (echo "$(YELLOW)API not running$(NC)" && exit 0)
	@echo "$(YELLOW)Testing embedding dimensions...$(NC)"
	@docker compose -p getinspired-dev exec -T postgres psql -U bible -d bibledb -t -c \
		"SELECT CASE WHEN COUNT(*) = 0 THEN 'No embeddings yet' \
		 WHEN COUNT(DISTINCT vector_dims(embedding)) = 1 THEN '✓ All embeddings consistent: ' || MAX(vector_dims(embedding))::text || ' dimensions' \
		 ELSE '✗ ERROR: Mixed dimensions!' END FROM verses WHERE embedding IS NOT NULL;" \
		2>/dev/null || echo "$(YELLOW)Database not accessible$(NC)"
	@echo "$(GREEN)✓ Dev functional tests complete$(NC)"

# ==================== Azure Production Build Commands ====================

# Get git SHA for image tagging (short 7-char version)
GIT_SHA := $(shell git rev-parse --short=7 HEAD 2>/dev/null || echo "latest")

docker-build-prod: docker-build-prod-backend docker-build-prod-frontend ## Build and push all images to ACR (tagged with git SHA)
	@echo "$(GREEN)✓ All production images built and pushed with tag: $(GIT_SHA)$(NC)"

docker-build-prod-backend: ## Build and push backend image to ACR (tagged with git SHA)
	@echo "$(BLUE)Building and pushing backend to ACR (tag: $(GIT_SHA))...$(NC)"
	@if [ ! -f .env.production ]; then \
		echo "$(YELLOW)Error: .env.production not found$(NC)"; \
		exit 1; \
	fi
	@source .env.production && az acr login --name $$ACR_NAME && \
	docker build -t $$ACR_NAME.azurecr.io/bible-backend:$(GIT_SHA) \
		-t $$ACR_NAME.azurecr.io/bible-backend:latest ./api && \
	docker push $$ACR_NAME.azurecr.io/bible-backend:$(GIT_SHA) && \
	docker push $$ACR_NAME.azurecr.io/bible-backend:latest
	@echo "$(GREEN)✓ Backend image pushed to ACR ($(GIT_SHA))$(NC)"

docker-build-prod-frontend: ## Build and push frontend image to ACR (tagged with git SHA)
	@echo "$(BLUE)Building and pushing frontend to ACR (tag: $(GIT_SHA))...$(NC)"
	@if [ ! -f .env.production ]; then \
		echo "$(YELLOW)Error: .env.production not found$(NC)"; \
		exit 1; \
	fi
	@# Stage CHANGELOG.md into the build context (docker build context is ./frontend,
	@# so the repo-root CHANGELOG.md is otherwise invisible inside the container).
	@# The trap ensures cleanup even on build failure.
	@cp CHANGELOG.md frontend/CHANGELOG.md; \
	trap 'rm -f frontend/CHANGELOG.md' EXIT; \
	source .env.production && az acr login --name $$ACR_NAME && \
	docker build --no-cache -t $$ACR_NAME.azurecr.io/bible-frontend:$(GIT_SHA) \
		-t $$ACR_NAME.azurecr.io/bible-frontend:latest \
		--target production \
		--build-arg NEXT_PUBLIC_API_URL="$$NEXT_PUBLIC_API_URL" ./frontend && \
	docker push $$ACR_NAME.azurecr.io/bible-frontend:$(GIT_SHA) && \
	docker push $$ACR_NAME.azurecr.io/bible-frontend:latest
	@$(MAKE) docker-verify-frontend
	@echo "$(GREEN)✓ Frontend image pushed to ACR ($(GIT_SHA))$(NC)"

docker-verify-frontend: ## Verify frontend image has correct API URL baked in
	@echo "$(BLUE)Verifying frontend image configuration...$(NC)"
	@source .env.production && \
	IMAGE="$$ACR_NAME.azurecr.io/bible-frontend:$(GIT_SHA)" && \
	echo "$(YELLOW)Checking image: $$IMAGE$(NC)" && \
	if docker run --rm $$IMAGE sh -c "grep -r 'localhost:8000' .next/ 2>/dev/null" | head -1 | grep -q .; then \
		echo "$(YELLOW)ERROR: localhost:8000 found in image - NEXT_PUBLIC_API_URL not applied!$(NC)"; \
		exit 1; \
	else \
		echo "$(GREEN)✓ No localhost:8000 found in image$(NC)"; \
	fi && \
	if docker run --rm $$IMAGE sh -c "grep -r '$$NEXT_PUBLIC_API_URL' .next/ 2>/dev/null" | head -1 | grep -q .; then \
		echo "$(GREEN)✓ Correct API URL found: $$NEXT_PUBLIC_API_URL$(NC)"; \
	else \
		echo "$(YELLOW)Warning: Could not verify API URL (may be minified)$(NC)"; \
	fi

docker-update-tfvars: ## Update terraform.tfvars with current git SHA image tags
	@echo "$(BLUE)Updating terraform.tfvars with image tag: $(GIT_SHA)...$(NC)"
	@source .env.production && \
	sed -i 's|backend_image  = ".*"|backend_image  = "'$$ACR_NAME'.azurecr.io/bible-backend:$(GIT_SHA)"|' $(TF_DIR)/terraform.tfvars && \
	sed -i 's|frontend_image = ".*"|frontend_image = "'$$ACR_NAME'.azurecr.io/bible-frontend:$(GIT_SHA)"|' $(TF_DIR)/terraform.tfvars
	@echo "$(GREEN)✓ terraform.tfvars updated with tag: $(GIT_SHA)$(NC)"
	@grep -E "^(backend|frontend)_image" $(TF_DIR)/terraform.tfvars

docker-deploy-prod: ## Deploy images to Azure Container Apps via Terraform
	@echo "$(BLUE)Deploying to Azure Container Apps via Terraform...$(NC)"
	@$(MAKE) docker-update-tfvars
	@$(MAKE) tf-apply-auto
	@echo "$(GREEN)✓ Deployment complete (tag: $(GIT_SHA))$(NC)"

docker-deploy-prod-quick: ## Deploy images directly via az CLI (faster, no Terraform)
	@echo "$(BLUE)Deploying to Azure Container Apps (quick mode)...$(NC)"
	@source .env.production && \
	az containerapp update \
		--name $(CA_BACKEND) \
		--resource-group $(CA_RG) \
		--image $$ACR_NAME.azurecr.io/bible-backend:$(GIT_SHA) && \
	az containerapp update \
		--name $(CA_FRONTEND) \
		--resource-group $(CA_RG) \
		--image $$ACR_NAME.azurecr.io/bible-frontend:$(GIT_SHA)
	@echo "$(GREEN)✓ Deployment complete (tag: $(GIT_SHA))$(NC)"

docker-build-deploy-prod: docker-build-prod docker-deploy-prod ## Build, push, and deploy all images
	@echo "$(GREEN)✓ Full production deployment complete (tag: $(GIT_SHA))$(NC)"

# Capture first: in `az ... | xargs` the pipeline status is xargs's, so a failed `az` (not
# logged in, wrong subscription) used to print nothing and exit 0.
docker-get-backend-url: ## Get the backend URL from Azure
	@FQDN=$$(az containerapp show \
		--name $(CA_BACKEND) \
		--resource-group $(CA_RG) \
		--query "properties.configuration.ingress.fqdn" -o tsv) && \
	[ -n "$$FQDN" ] && echo "https://$$FQDN"

update-env-backend-url: ## Update .env.production with current Azure backend URL
	@./scripts/update-env-backend-url.sh

# ==================== Azure ACR Image Management ====================

# Resource suffix (same as used for PostgreSQL and other Azure resources)
RESOURCE_SUFFIX := mb0172

# ACR name built from suffix
ACR_NAME := bibleappacr$(RESOURCE_SUFFIX)

# `az ... 2>/dev/null | head || echo` never fell through to the echo (the pipeline status is
# head's) and swallowed auth errors, so a logged-out run printed nothing and exited 0.
# Capture into a variable so a failed az fails the target and its stderr stays visible.
az-acr-list-images: ## List all image tags with creation dates from ACR
	@echo "$(BLUE)Listing images in ACR...$(NC)"
	@for REPO in bible-backend bible-frontend; do \
		echo ""; \
		echo "$(YELLOW)=== Images ($$REPO) ===$(NC)"; \
		OUT=$$(az acr repository show-tags \
			--name $(ACR_NAME) \
			--repository $$REPO \
			--orderby time_desc \
			--detail \
			--output table) || exit 1; \
		printf '%s\n' "$$OUT" | head -20; \
	done

az-acr-list-tags: ## List image tags for backend and frontend (quick view)
	@echo "$(BLUE)Listing image tags in ACR...$(NC)"
	@for REPO in bible-backend bible-frontend; do \
		echo ""; \
		echo "$(YELLOW)=== Tags ($$REPO) ===$(NC)"; \
		OUT=$$(az acr repository show-tags \
			--name $(ACR_NAME) \
			--repository $$REPO \
			--orderby time_desc \
			--output tsv) || exit 1; \
		printf '%s\n' "$$OUT" | head -15; \
	done

az-deployed-images: ## Show currently deployed images with digest info
	@echo "$(BLUE)Checking deployed images in Azure Container Apps...$(NC)"
	@echo ""
	@echo "$(YELLOW)=== Backend ($(CA_BACKEND)) ===$(NC)"
	@BACKEND_IMAGE=$$(az containerapp show \
		--name $(CA_BACKEND) \
		--resource-group $(CA_RG) \
		--query "properties.template.containers[0].image" -o tsv) || BACKEND_IMAGE=""; \
	if [ -n "$$BACKEND_IMAGE" ]; then \
		echo "  Image: $$BACKEND_IMAGE"; \
		TAG=$$(echo "$$BACKEND_IMAGE" | sed 's/.*://'); \
		echo "  $(YELLOW)Resolving digest for tag '$$TAG'...$(NC)"; \
		az acr repository show-tags \
			--name $(ACR_NAME) \
			--repository bible-backend \
			--detail \
			--query "[?name=='$$TAG'].{Tag: name, Digest: digest, Created: createdTime}" \
			--output table 2>/dev/null || echo "  $(YELLOW)Could not resolve digest$(NC)"; \
	else \
		echo "  $(YELLOW)Could not retrieve backend image$(NC)"; \
		exit 1; \
	fi
	@echo ""
	@echo "$(YELLOW)=== Frontend ($(CA_FRONTEND)) ===$(NC)"
	@FRONTEND_IMAGE=$$(az containerapp show \
		--name $(CA_FRONTEND) \
		--resource-group $(CA_RG) \
		--query "properties.template.containers[0].image" -o tsv) || FRONTEND_IMAGE=""; \
	if [ -n "$$FRONTEND_IMAGE" ]; then \
		echo "  Image: $$FRONTEND_IMAGE"; \
		TAG=$$(echo "$$FRONTEND_IMAGE" | sed 's/.*://'); \
		echo "  $(YELLOW)Resolving digest for tag '$$TAG'...$(NC)"; \
		az acr repository show-tags \
			--name $(ACR_NAME) \
			--repository bible-frontend \
			--detail \
			--query "[?name=='$$TAG'].{Tag: name, Digest: digest, Created: createdTime}" \
			--output table 2>/dev/null || echo "  $(YELLOW)Could not resolve digest$(NC)"; \
	else \
		echo "  $(YELLOW)Could not retrieve frontend image$(NC)"; \
		exit 1; \
	fi
	@echo ""
	@echo "$(GREEN)✓ Deployment check complete$(NC)"

az-image-info: ## Show detailed info for a specific image (usage: make az-image-info REPO=bible-backend TAG=latest)
	@if [ -z "$(REPO)" ] || [ -z "$(TAG)" ]; then \
		echo "$(YELLOW)Usage: make az-image-info REPO=bible-backend TAG=abc1234$(NC)"; \
		echo "$(YELLOW)  REPO: bible-backend or bible-frontend$(NC)"; \
		echo "$(YELLOW)  TAG: image tag (e.g., latest, abc1234, full SHA)$(NC)"; \
		exit 1; \
	fi
	@echo "$(BLUE)Getting info for $(REPO):$(TAG)...$(NC)"
	@az acr repository show-tags \
		--name $(ACR_NAME) \
		--repository $(REPO) \
		--detail \
		--query "[?name=='$(TAG)']" \
		--output yaml 2>/dev/null || echo "$(YELLOW)Image not found$(NC)"

# ==================== Azure PostgreSQL Commands ====================

# PostgreSQL server name (using shared RESOURCE_SUFFIX)
PG_SERVER := bible-app-db-$(RESOURCE_SUFFIX)
PG_RG := bible-app-rg

# ---- Backup & restore (see docs/HOW-TO-BACKUP-RESTORE-DATABASE.md) ----
# All of these delegate to scripts/db-backup-restore.sh, which owns the safety
# guards. Connection comes from DATABASE_URL (+ PGPASSWORD), never from a
# password on the command line.
DB_TOOL := PG_RG=$(PG_RG) PG_SERVER=$(PG_SERVER) bash scripts/db-backup-restore.sh

db-backup-info: ## Show backup retention + earliest restore point (read-only)
	@$(DB_TOOL) info

db-backup: ## Logical backup to backups/ (usage: DATABASE_URL=... make db-backup [DUMP=path])
	@$(DB_TOOL) dump

db-backup-schema: ## Schema-only backup — tiny, enough to rehearse a migration (usage: DATABASE_URL=... make db-backup-schema)
	@DUMP_ARGS="--schema-only $(DUMP_ARGS)" $(DB_TOOL) dump

db-restore-verify: ## Post-restore checklist: extensions, counts, HNSW, invalid indexes
	@$(DB_TOOL) verify

db-restore-local: ## Restore a dump into a local pgvector container (usage: make db-restore-local DUMP=backups/x.dump)
	@$(DB_TOOL) restore-local

db-restore-new-server: ## Azure PITR into a NEW server (usage: make db-restore-new-server NEW_SERVER=... RESTORE_POINT=2026-07-30T14:25:00Z)
	@$(DB_TOOL) restore-new-server

db-restore-same-server: ## DESTRUCTIVE — replace an existing database from a dump (usage: DATABASE_URL=... make db-restore-same-server DUMP=...)
	@$(DB_TOOL) restore-same-server

db-server-url: ## Print the DATABASE_URL for an Azure server (usage: make db-server-url SERVER=... [PG_DB=... DB_USER=...]; defaults come from deployment/terraform.tfvars)
	@SERVER="$(SERVER)" $(DB_TOOL) server-url

db-rehearse-alembic: ## Stage 1 of BITB-089: stamp -> check -> upgrade against a COPY of prod (usage: DATABASE_URL=<copy> PGPASSWORD=... make db-rehearse-alembic)
	@$(DB_TOOL) rehearse

db-delete-server: ## DESTRUCTIVE — delete a restored Azure server (usage: make db-delete-server SERVER=...)
	@SERVER="$(SERVER)" $(DB_TOOL) delete-server

# The firewall targets default to the production server but accept SERVER=, so
# the same commands work against a PITR copy (make db-restore-new-server).
PG_FW_SERVER = $(or $(SERVER),$(PG_SERVER))

# Flag contract for `az postgres flexible-server firewall-rule` (azure-cli 2.89, `-h`):
# --server-name/-s is the SERVER and --name/-n is the firewall rule; there is no
# --rule-name. (Learn pages for older CLIs show --name = server / --rule-name = rule;
# those are stale.) Pinned offline by scripts/test_make_targets.py.
# Also covered offline by tests/test_makefile_firewall.py.
# The echoes use `echo -e` because this Makefile sets SHELL := /bin/bash, whose
# builtin echo prints \033 literally without it.

az-pg-add-ip: ## Add your current IP to PostgreSQL firewall (usage: make az-pg-add-ip [SERVER=restored-copy])
	@echo -e "$(BLUE)Adding your IP to the firewall on $(PG_FW_SERVER)...$(NC)"
	@MY_IP=$$(curl -4 -fsS ifconfig.me) && [ -n "$$MY_IP" ] && \
	echo -e "$(YELLOW)Your IP: $$MY_IP$(NC)" && \
	az postgres flexible-server firewall-rule create \
		--resource-group "$(PG_RG)" \
		--server-name "$(PG_FW_SERVER)" \
		--name "$(PG_FW_SERVER)" \
		--start-ip-address "$$MY_IP" \
		--end-ip-address "$$MY_IP" && \
	echo -e "$(GREEN)✓ Firewall rule added for IP: $$MY_IP on $(PG_FW_SERVER)$(NC)"

az-pg-list-rules: ## List PostgreSQL firewall rules (usage: make az-pg-list-rules [SERVER=restored-copy])
	@echo -e "$(BLUE)Listing firewall rules on $(PG_FW_SERVER)...$(NC)"
	@az postgres flexible-server firewall-rule list \
		--resource-group "$(PG_RG)" \
		--server-name "$(PG_FW_SERVER)" \
		--output table

az-pg-remove-ip: ## Remove a firewall rule by name (usage: make az-pg-remove-ip RULE=rule-name [SERVER=restored-copy])
	@if [ -z "$(RULE)" ]; then \
		echo -e "$(YELLOW)Usage: make az-pg-remove-ip RULE=rule-name$(NC)"; \
		echo -e "$(YELLOW)Run 'make az-pg-list-rules' to see existing rules$(NC)"; \
		exit 1; \
	fi
	@echo -e "$(BLUE)Removing firewall rule $(RULE) from $(PG_FW_SERVER)...$(NC)"
	@az postgres flexible-server firewall-rule delete \
		--resource-group "$(PG_RG)" \
		--server-name "$(PG_FW_SERVER)" \
		--name "$(RULE)" \
		--yes && \
	echo -e "$(GREEN)✓ Firewall rule removed: $(RULE)$(NC)"

# ==================== Azure Container Apps Logs ====================

# Container Apps names
CA_BACKEND := bible-app-backend
CA_FRONTEND := bible-app-frontend
CA_RG := bible-app-rg

# BITB-319: scripts/az-logs.sh resolves the latest ready revision + a running replica before
# streaming. A bare `--follow` failed with "Got bad status from the logstream API: 500" when the
# app was scaled to zero or had several replicas. Live streams only show what happens while they
# are open; the *-query targets read past logs from Log Analytics.
AZ_LOGS := CA_RG="$(CA_RG)" bash scripts/az-logs.sh

az-logs-backend: ## Tail backend console logs live (resolves revision + replica)
	@$(AZ_LOGS) tail $(CA_BACKEND) console

az-logs-frontend: ## Tail frontend console logs live (resolves revision + replica)
	@$(AZ_LOGS) tail $(CA_FRONTEND) console

az-logs-backend-system: ## Tail backend system logs (startup, scaling events)
	@$(AZ_LOGS) tail $(CA_BACKEND) system

az-logs-frontend-system: ## Tail frontend system logs (startup, scaling events)
	@$(AZ_LOGS) tail $(CA_FRONTEND) system

az-logs-backend-query: ## Past backend logs from Log Analytics (usage: [HOURS=24] [LEVEL=ERROR|WARNING] [FILTER=text] [LIMIT=200])
	@$(AZ_LOGS) query $(CA_BACKEND)

az-logs-frontend-query: ## Past frontend logs from Log Analytics (usage: [HOURS=24] [LEVEL=ERROR|WARNING] [FILTER=text] [LIMIT=200])
	@$(AZ_LOGS) query $(CA_FRONTEND)

az-chat-stream-errors: ## Hourly counts of chat-stream failure signals from Log Analytics (usage: [DAYS=7])
	@$(AZ_LOGS) chat-stream-errors

# ==================== Terraform Commands ====================

TF_DIR := deployment
TF_VARS := -var-file="terraform.tfvars"
TF_SECRETS := -var-file="terraform.tfvars.secrets"

tf-check-version: ## Check if local Terraform version matches pipeline version
	@echo "$(BLUE)Checking Terraform version consistency...$(NC)"
	@PIPELINE_VERSION=$$(grep 'TF_VERSION:' .github/workflows/azure-deploy.yml | head -1 | sed 's/.*"\(.*\)"/\1/'); \
	LOCAL_VERSION=$$(terraform version | head -1 | sed 's/Terraform v//'); \
	echo "  Pipeline version: $$PIPELINE_VERSION"; \
	echo "  Local version:    $$LOCAL_VERSION"; \
	if [ "$$PIPELINE_VERSION" != "$$LOCAL_VERSION" ]; then \
		echo ""; \
		echo "$(YELLOW)⚠ WARNING: Version mismatch!$(NC)"; \
		echo "$(YELLOW)  Pipeline uses Terraform $$PIPELINE_VERSION$(NC)"; \
		echo "$(YELLOW)  You have Terraform $$LOCAL_VERSION$(NC)"; \
		echo ""; \
		echo "$(YELLOW)  This may cause state file compatibility issues.$(NC)"; \
		echo "$(YELLOW)  Consider installing Terraform $$PIPELINE_VERSION or updating the pipeline.$(NC)"; \
	else \
		echo "$(GREEN)✓ Terraform versions match$(NC)"; \
	fi

tf-init: tf-check-version ## Initialize Terraform
	@echo "$(BLUE)Initializing Terraform...$(NC)"
	@if [ -f "$(TF_DIR)/backend.hcl" ]; then \
		echo "$(YELLOW)Using backend.hcl for backend configuration$(NC)"; \
		cd $(TF_DIR) && terraform init -backend-config=backend.hcl; \
	else \
		echo "$(YELLOW)Detecting storage account from Azure...$(NC)"; \
		STORAGE_ACCOUNT=$$(az storage account list --resource-group bible-app-tfstate-rg --query "[0].name" -o tsv 2>/dev/null); \
		if [ -n "$$STORAGE_ACCOUNT" ]; then \
			echo "$(YELLOW)Found storage account: $$STORAGE_ACCOUNT$(NC)"; \
			cd $(TF_DIR) && terraform init \
				-backend-config="storage_account_name=$$STORAGE_ACCOUNT" \
				-backend-config="resource_group_name=bible-app-tfstate-rg" \
				-backend-config="container_name=tfstate" \
				-backend-config="key=bible-app.tfstate"; \
		else \
			echo "$(YELLOW)Error: Could not find storage account. Create backend.hcl or ensure Azure CLI is logged in$(NC)"; \
			exit 1; \
		fi; \
	fi
	@echo "$(GREEN)✓ Terraform initialized$(NC)"

tf-plan: ## Run Terraform plan (preview changes)
	@echo "$(BLUE)Running Terraform plan...$(NC)"
	@if [ ! -f "$(TF_DIR)/terraform.tfvars.secrets" ]; then \
		echo "$(YELLOW)Warning: terraform.tfvars.secrets not found$(NC)"; \
		echo "$(YELLOW)Copy terraform.tfvars.secrets.example and fill in your secrets$(NC)"; \
		exit 1; \
	fi
	@cd $(TF_DIR) && terraform plan $(TF_VARS) $(TF_SECRETS)
	@echo "$(GREEN)✓ Terraform plan complete$(NC)"

tf-apply: ## Apply Terraform changes
	@echo "$(BLUE)Applying Terraform changes...$(NC)"
	@if [ ! -f "$(TF_DIR)/terraform.tfvars.secrets" ]; then \
		echo "$(YELLOW)Error: terraform.tfvars.secrets not found$(NC)"; \
		exit 1; \
	fi
	@cd $(TF_DIR) && terraform apply $(TF_VARS) $(TF_SECRETS)
	@echo "$(GREEN)✓ Terraform apply complete$(NC)"

tf-apply-auto: ## Apply Terraform changes (auto-approve)
	@echo "$(BLUE)Applying Terraform changes (auto-approve)...$(NC)"
	@if [ ! -f "$(TF_DIR)/terraform.tfvars.secrets" ]; then \
		echo "$(YELLOW)Error: terraform.tfvars.secrets not found$(NC)"; \
		exit 1; \
	fi
	@cd $(TF_DIR) && terraform apply $(TF_VARS) $(TF_SECRETS) -auto-approve
	@echo "$(GREEN)✓ Terraform apply complete$(NC)"

tf-destroy: ## Destroy Terraform infrastructure
	@echo "$(YELLOW)WARNING: This will destroy all infrastructure!$(NC)"
	@if [ ! -f "$(TF_DIR)/terraform.tfvars.secrets" ]; then \
		echo "$(YELLOW)Error: terraform.tfvars.secrets not found$(NC)"; \
		exit 1; \
	fi
	@cd $(TF_DIR) && terraform destroy $(TF_VARS) $(TF_SECRETS)
	@echo "$(GREEN)✓ Terraform destroy complete$(NC)"

tf-fmt: ## Format Terraform files
	@echo "$(BLUE)Formatting Terraform files...$(NC)"
	@cd $(TF_DIR) && terraform fmt -recursive
	@echo "$(GREEN)✓ Terraform files formatted$(NC)"

tf-validate: ## Validate Terraform configuration
	@echo "$(BLUE)Validating Terraform configuration...$(NC)"
	@cd $(TF_DIR) && terraform init -backend=false -upgrade > /dev/null 2>&1
	@cd $(TF_DIR) && terraform validate
	@echo "$(GREEN)✓ Terraform configuration valid$(NC)"

tf-output: ## Show Terraform outputs
	@echo "$(BLUE)Terraform outputs:$(NC)"
	@cd $(TF_DIR) && terraform output

tf-refresh: ## Refresh Terraform state
	@echo "$(BLUE)Refreshing Terraform state...$(NC)"
	@if [ ! -f "$(TF_DIR)/terraform.tfvars.secrets" ]; then \
		echo "$(YELLOW)Error: terraform.tfvars.secrets not found$(NC)"; \
		exit 1; \
	fi
	@cd $(TF_DIR) && terraform refresh $(TF_VARS) $(TF_SECRETS)
	@echo "$(GREEN)✓ Terraform state refreshed$(NC)"

tf-state-list: ## List resources in Terraform state
	@echo "$(BLUE)Resources in Terraform state:$(NC)"
	@cd $(TF_DIR) && terraform state list

repo-metrics: ## Regenerate repo productivity dashboard + report (docs/metrics/) from git history
	@echo "$(BLUE)Analyzing git history...$(NC)"
	@git fetch origin main --tags --quiet 2>/dev/null || echo "$(YELLOW)⚠ could not fetch origin/main — using local state$(NC)"
	@$(PYTHON_VERSION) tools/repo-metrics/analyze.py
	@$(PYTHON_VERSION) tools/repo-metrics/render.py
	@echo "$(GREEN)✓ docs/metrics/index.html and docs/metrics/report.md updated$(NC)"

audit-metrics: ## Regenerate audit trend dashboard + report (docs/audits/metrics/) from audit reports
	@echo "$(BLUE)Analyzing audit reports and worktree...$(NC)"
	@$(PYTHON_VERSION) tools/audit-metrics/test_analyze.py
	@$(PYTHON_VERSION) tools/audit-metrics/analyze.py
	@$(PYTHON_VERSION) tools/audit-metrics/render.py
	@echo "$(GREEN)✓ docs/audits/metrics/index.html and docs/audits/metrics/report.md updated$(NC)"
