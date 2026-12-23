#!/usr/bin/env python3
"""Generate complete opencode.json from .opencode/agents/*.md files.

Per-agent settings (model, fallback_models, tools, permission, prompt) are
sourced from the frontmatter of `.opencode/agents/*.md`, which is the single
source of truth. The global settings below have no other home: they used to
live inline in the (removed, BITB-285) deployment/kubeopencode/agent.yaml under
`spec.config`, which
is now replaced by `spec.configRef` pointing at a ConfigMap built from this
file's output.
"""

import json
import pathlib
import subprocess
import sys
import os

import yaml

AGENTS_DIR = pathlib.Path(".opencode/agents")
SCHEMA = "https://opencode.ai/config.json"

# BITB-236: paid primaries on high-stakes lanes (glm-5.3 / deepseek-v3.2-exp);
# gpt-oss-120b RETIRED (41.8% Aider, weakest on ranking).
# BITB-279 (2026-11-08 21:30 key-exhaustion incident): the old tier-1 hops
# pointed at the opencode Zen gateway (`opencode/nemotron-3-ultra-free`,
# `opencode/mimo-v2.6-flash-free`) for which this pod has NO credentials —
# dead on arrival, so a failed primary had no working failover, and the paid
# tier-2 shared the same exhausted OpenRouter key. Cross-provider tier-1 is
# impossible now: OpenRouter is the only provider with credentials here AND
# the only free slate (12 `nvidia/nemotron-*:free` variants, audited
# 2026-11-08). The invariant that survives the observed failure is a FREE
# tier-1: `:free` models draw no credit, so the chain keeps serving while
# the paid key is exhausted.
#
# Chain design — paid primary on workhorse/skeptic lanes, tier-1 always a
# free `openrouter/:free` model, tier-2 always PAID (the OTHER paid model
# of the pair):
#   - Workhorse/Builders (6 agents + global builtins + orchestrator):
#     primary — `openrouter/z-ai/glm-5.3` (paid), tier 1 —
#     `openrouter/nvidia/nemotron-3-ultra-550b-a55b:free`, tier 2 —
#     `openrouter/deepseek/deepseek-v3.2-exp` (paid).
#   - Skeptics (4 agents):
#     primary — `openrouter/deepseek/deepseek-v3.2-exp` (paid), tier 1 —
#     ultra-free, tier 2 — `openrouter/z-ai/glm-5.3` (paid).
#   - Mechanical (2 agents, free by design per BITB-236): primary — the
#     local llama.cpp server `llama-cpp/gemma-4-26b` (BITB-365: mechanical
#     lanes burn free-tier quota on low-value work; the local server is
#     zero-cost, rate-limit-free, and private), tier 1 —
#     `openrouter/nvidia/nemotron-3.5-lightning:free` (the safety net when
#     the local server is unreachable), tier 2 — `openrouter/z-ai/glm-5.3`
#     (paid).
#   - small_model (title/summary/compaction) — lightning-free: cheap ops
#     stay free-tier and light.
#   - tier 2 is ALWAYS paid and always OpenRouter (enforce_openrouter_for_paid
#     — whose one exemption is the zero-cost self-hosted llama-cpp provider).
DEFAULT_MODEL = "openrouter/z-ai/glm-5.3"
DEFAULT_SMALL_MODEL = "openrouter/nvidia/nemotron-3.5-lightning:free"
# Live-catalog-verified IDs (glm/deepseek via `opencode models` 2026-10-24;
# both nemotron `:free` variants re-verified in the 2026-11-08 OpenRouter
# audit — see the BITB-279 story):
GLM_5_3 = "openrouter/z-ai/glm-5.3"
DEEPSEEK_V3_2_EXP = "openrouter/deepseek/deepseek-v3.2-exp"
OR_STRONG_FREE = "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free"

# Built-in (non-.md) agents still need a fallback so they degrade instead of
# hard-failing when the primary provider returns 429/5xx.
# Builtins inherit the global model (GLM-5.3), so their tier-1 hop is the
# strong free workhorse; paid DeepSeek-V3.2-Exp stays the last hop (BITB-279).
BUILTIN_AGENTS = {
    "build": {"mode": "primary"},
    "plan": {"mode": "primary"},
    "general": {},
    "explore": {},
    "compaction": {},
    "title": {},
    "summary": {},
}

# Fallback routing is executed by this plugin; without it `fallback_models`
# is inert. 401/402/403 are included because a provider returning an auth or
# quota error (e.g. GitHub Copilot subscription credits exhausted → 403, or
# the PAT-rejected "not supported for this endpoint" 400) must still fail over
# to a different provider rather than hard-failing the agent.
PLUGIN = [
    [
        "opencode-runtime-fallback@0.2.4",
        {
            "enabled": True,
            "retry_on_errors": [400, 401, 402, 403, 429, 500, 502, 503, 504],
            "retryable_error_patterns": [
                "upstream error",
                "temporarily overloaded",
                "service temporarily unavailable",
                "subscription",
                "quota",
                "credits",
                "exceeded",
                "insufficient",
                "not supported for this endpoint",
                "bad request",
            ],
            "max_fallback_attempts": 2,
            "cooldown_seconds": 120,
            "timeout_seconds": 45,
            "notify_on_fallback": True,
        },
    ],
    # BITB-269: the task-reliability plugin (BITB-169) MUST also load in the
    # KubeOpenCode pod. Load-path design (verified 2026-11-08 against
    # opencode 1.18.31):
    #
    #   - `make sync-opencode-configmap` syncs ONLY opencode.json into the
    #     `opencode-config` ConfigMap → /tools/opencode.json (OPENCODE_CONFIG).
    #     The plugin .ts file is never synced, and plugin auto-discovery scans
    #     `.opencode/plugin/` under the EFFECTIVE project root, which in the
    #     pod is /workspace (WORKSPACE_DIR, PVC) — empty. The plugin source
    #     only exists in the repo checkout at /workspace/repo/.opencode/plugin/,
    #     so an absolute file:// URL is the only way the pod loads it.
    #   - DELIVERY (2026-11-08 live incident fix, T-1254PLG): this path points
    #     INTO the pod's shared checkout, which nothing updated after the
    #     initial clone — the config was synced while the checkout sat 6 days
    #     stale, and the OLD plugin it pointed at was rejected by the runtime
    #     (`failed to load plugin … error="Plugin export is not a function"`,
    #     runtime log 18:52:00Z). `make sync-opencode-configmap` therefore
    #     also runs scripts/sync-opencode-workspace.sh, which fast-forwards
    #     /workspace/repo to origin/main (ff-only, never rewrites; attached
    #     worktrees unaffected) and runs the plugin's unit tests in the pod
    #     BEFORE the ConfigMap is touched. MERGE THE PR FIRST, then sync.
    #   - LOADER CONTRACT (empirically pinned, opencode 1.18.31): the plugin
    #     module's runtime export surface must be EXACTLY the default
    #     export (since BITB-471 an object with `server()`, for OpenCode 1,
    #     and `setup()`, for OpenCode 2). The loader iterates Object.values(module): any
    #     non-function export (a string/number constant) fails the whole
    #     load with `Plugin export is not a function`, and every function
    #     export is CALLED as plugin(ctx, options) — a co-resident helper
    #     throws with the wrong args. Helpers therefore live in
    #     .opencode/lib/task-reliability-helpers.ts (imported, NEVER
    #     re-exported); task-reliability.test.ts asserts the export surface
    #     and opencode-ci.yml runs the suite on every .opencode/** change.
    #   - On developer laptops the absolute path usually does not resolve.
    #     Empirically verified: opencode 1.18.31 tolerates a missing file://
    #     plugin entry — `opencode serve` starts and listens, and a full
    #     `opencode run` session completes (the entry is silently skipped;
    #     no startup or session failure). Laptops additionally get the plugin
    #     for free via auto-discovery in the repo checkout.
    #   - Duplicate loading (explicit entry + auto-discovery) is harmless: the
    #     registry is an append-only JSONL event log.
    #
    # The plugin itself records subagent `question.asked` events as
    # `status: "asking"` registry lines and marks (and best-effort aborts)
    # children inactive for TASK_RELIABILITY_STUCK_SECONDS (default 1200s) —
    # the 2026-11-07 9h34m orchestrator hang class (BITB-269) — and, for
    # silently-stalled LLM streams (BITB-270, the "Class B" hang that the
    # error-driven fallback plugin cannot see), children whose stream is
    # idle beyond STREAM_IDLE_SECONDS (default 180s) with no tool call in
    # flight get one `status: "stalled-stream"` line plus the same
    # best-effort abort. On 1.18.31 the `session.created` parent linkage
    # arrives nested in `properties.info.parentID` (pinned by test), so
    # created lines and watchdog tracking work against the live event shape.
    "file:///workspace/repo/.opencode/plugin/task-reliability.ts",
]

# BITB-363: the privately-hosted llama.cpp server as an OPT-IN provider —
# selected explicitly via `--model llama-cpp/gemma-4-26b` or a per-agent
# `model:` frontmatter. It is never the global default and never a fallback
# hop: the fallback graph stays OpenRouter-only (enforce_openrouter_for_paid
# plus the BITB-279 free-tier tier-1 invariant), and this provider is
# self-hosted and free. The egress path is opened by the supplemental netpol
# `agent-egress-llama` (BITB-362). V1 config shape, validated live on
# opencode 1.18.31 against the pod's working config: singular top-level
# "provider", "api": "openai-compatible". The baseURL host is committed here
# by design — the generator is the reproducible source for the generated
# opencode.json — and follows the same single-home rule as the netpol
# manifest: the address is not to be copy-pasted anywhere else.
LLAMA_CPP_BASE_URL = os.environ.get(
    "LLAMA_CPP_BASE_URL", "http://192.168.178.150:8080/v1"
)

# Session compaction configuration
SESSION_COMPACTION = {
    "enabled": True,
    "percentage": 0.5,
    "min_threshold": 8000,
    "recent_turns_to_keep": 15,
    "context_overrides": {
        "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free": 128000,
        "openrouter/deepseek/deepseek-v3.2-exp": 200000,
    },
}

COMPACTION_AGENT_PROMPT = """You are a session compaction specialist. Given conversation history and token budget, produce compacted version preserving: system prompt + agent instructions (always), last 15 user/assistant turns, key decisions/file paths/code changes, subagent results (objective→outcome→findings), tool outputs (summary + reference ID). Output JSON: {"compacted_history": [...], "summary": "...", "dropped_tokens": N}"""


def resolve_context_windows(config: dict) -> dict[str, int]:
    """Resolve context windows for all configured models.

    Returns mapping of model_id -> context_window.
    """
    # Start with static overrides from config
    context_windows = dict(SESSION_COMPACTION["context_overrides"])

    # Add provider-defined limits
    provider = config.get("provider", {})
    for provider_name, provider_config in provider.items():
        models = provider_config.get("models", {})
        for model_name, model_config in models.items():
            limit = model_config.get("limit", {})
            context = limit.get("context")
            if context:
                model_id = f"{provider_name}/{model_name}"
                context_windows[model_id] = context

    # Query llama.cpp for local models
    llama_cpp_config = provider.get("llama-cpp", {})
    base_url = llama_cpp_config.get("options", {}).get("baseURL", LLAMA_CPP_BASE_URL)
    if base_url:
        # Try to get dynamic context from llama.cpp
        try:
            script_path = pathlib.Path(__file__).parent / "get_llama_context.py"
            if script_path.exists():
                env = os.environ.copy()
                env["LLAMA_CPP_BASE_URL"] = base_url
                result = subprocess.run(
                    [sys.executable, str(script_path), "--base-url", base_url],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    env=env,
                )
                if result.returncode == 0:
                    dynamic = json.loads(result.stdout)
                    for model_id, ctx in dynamic.items():
                        full_id = f"llama-cpp/{model_id}"
                        context_windows[full_id] = ctx
        except Exception as e:
            print(f"Warning: Failed to query llama.cpp context: {e}", file=sys.stderr)

    return context_windows


def calculate_compaction_thresholds(context_windows: dict[str, int]) -> dict[str, int]:
    """Calculate compaction threshold per model."""
    percentage = SESSION_COMPACTION["percentage"]
    min_threshold = SESSION_COMPACTION["min_threshold"]
    thresholds = {}
    for model_id, window in context_windows.items():
        threshold = max(int(window * percentage), min_threshold)
        thresholds[model_id] = threshold
    return thresholds


PROVIDER = {
    "opencode": {
        "options": {
            "timeout": 600000,
            "headerTimeout": 60000,
            "chunkTimeout": 120000,
            "setCacheKey": True,
        }
    },
    # BITB-286 (2026-11-27 OpenRouter degradation): every paid/openrouter/*
    # model ran on opencode's defaults because only the "opencode" provider
    # had explicit options. Verified against the opencode 1.18.31 binary
    # (/tools/opencode): `V.chunkTimeout ?? 300000`, `V.headerTimeout ??
    # 300000` — the "timeout" knob applies ONLY when set (AbortSignal.timeout
    # is pushed only when V.timeout is defined, so there is NO overall cap by
    # default). Observed failure profile (Nov 27 runtime log, 81/82 stream
    # errors same-day): 24× "SSE read timed out" (mid-stream stalls during
    # long reasoning phases) and 10× "ProviderHeaderTimeoutError: headers
    # timed out after 300000ms" (first-byte delay hitting the 5-min default).
    # Knob mapping:
    #   - headerTimeout 180000 (3 min): healthy requests return headers in
    #     seconds; a genuinely dead first byte now aborts ~2 min sooner than
    #     the 300000 default, so the fallback chain engages that much faster.
    #   - chunkTimeout 300000 (5 min): pins the default max silence between
    #     SSE chunks — long silent reasoning phases survive; the value is
    #     explicit so a future default change cannot silently reintroduce
    #     the mid-stream kills.
    #   - timeout 1800000 (30 min): adds the missing overall cap for big
    #     turns without the 5-min header window misfiring on them.
    # Interplay with the task-reliability plugin (STREAM_IDLE_SECONDS=180):
    # the plugin only watches tracked CHILD sessions, so the raised
    # chunkTimeout protects the parent/orchestrator session; child streams
    # keep the tighter 180s watchdog as their effective idle bound (see
    # .opencode/plugin/task-reliability.ts).
    "openrouter": {
        "options": {
            "timeout": 1800000,  # 30 min overall request cap (big turns)
            "headerTimeout": 180000,  # 3 min first-byte wait
            "chunkTimeout": 300000,  # 5 min max silence between SSE chunks
        }
    },
    "llama-cpp": {
        "api": "openai-compatible",
        "name": "llama.cpp Server",
        "options": {
            "baseURL": LLAMA_CPP_BASE_URL,
            # Not a secret: the LAN llama.cpp server ignores auth; "dummy"
            # only satisfies opencode's non-empty-key requirement (mirrored
            # from the live-validated workspace config, BITB-363).
            "apiKey": "dummy",  # pragma: allowlist secret
            "timeout": False,
            "headerTimeout": False,
            "chunkTimeout": False,
        },
        "models": {
            "gemma-4-26b": {
                "id": "unsloth/gemma-4-26B-A4B-it-GGUF:UD-Q4_K_M",
                "name": "Gemma 4 26B (Q4_K_M)",
                "limit": {
                    "context": 32768,
                    "output": 8192,
                },
            }
        },
    },
}


# Appended to every .md agent prompt. Two failure modes seen in live
# delegation smoke tests motivated this:
#   1. fullstack-engineer claimed it owned `/backend` — this repo uses `api/`.
#   2. Agents asked to name an escalation target invented non-existent agents
#      ("Backend Engineer", "Design Agent") because no agent knew its siblings.
# Keeping this in the generator rather than duplicated across the .md files
# means new agents inherit it for free and the roster cannot drift.
REPO_LAYOUT = """\
## Repository layout (authoritative)

| Path | Contents |
| ---- | -------- |
| `api/` | Python 3.12 / FastAPI backend. **The backend lives here — there is no `/backend` directory.** |
| `frontend/` | Next.js / React / TypeScript web app |
| `android/` | Kotlin / Jetpack Compose Android app |
| `deployment/` | Terraform configs for Azure, KubeOpenCode manifests |
| `scripts/` | DB init, embedding generation, migrations, env validation |
| `data/` | Bible data files |
| `docs/` | Documentation, `BACKLOG_STORIES/` (story front matter = backlog; query with `make backlog`) |

Never invent or assume a path. If you need a directory that is not listed
above, verify it exists before relying on it."""

HANDOFF_RULES = """\
When a request falls outside your scope, do not attempt it and do not invent
an agent name. Name the correct agent from the roster above and hand the work
back to `orchestrator`, which owns planning and delegation."""


def build_shared_context(agents: dict) -> str:
    """Build the shared prompt suffix, with the roster derived from the agents.

    Deriving the roster from the parsed agents (rather than hardcoding it)
    guarantees it stays in sync as agents are added, removed, or re-scoped.
    """
    rows = "\n".join(
        f"| `{name}` | {spec.get('description', '').strip()} |"
        for name, spec in sorted(agents.items())
    )
    roster = (
        "## Agent roster (your siblings)\n\n| Agent | Responsibility |\n| ----- | -------------- |\n"
        + rows
    )
    return f"\n\n---\n\n{REPO_LAYOUT}\n\n{roster}\n\n{HANDOFF_RULES}\n"


def parse_agent_md(path: pathlib.Path):
    content = path.read_text()
    if not content.startswith("---"):
        raise ValueError(f"{path}: missing frontmatter")
    parts = content.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"{path}: invalid frontmatter format")
    fm = yaml.safe_load(parts[1])
    body = parts[2].strip()

    agent = {
        "description": fm.get("description", ""),
        "mode": fm.get("mode", "subagent"),
        "model": fm.get("model"),
        "prompt": body,
    }

    fallback = fm.get("fallback_models") or [OR_STRONG_FREE, DEEPSEEK_V3_2_EXP]
    agent["fallback_models"] = fallback

    # Only forwarded when declared, so the generated config stays minimal.
    for optional in ("tools", "permission"):
        if optional in fm:
            agent[optional] = fm[optional]

    return path.stem, agent


def enforce_openrouter_for_paid(config: dict) -> None:
    """Fail generation if a billable model is not served via OpenRouter.

    Convention: free-tier models (":free" / "-free" suffix) may live on any
    provider; anything billable must be "openrouter/..." — the only provider
    in this graph backed by our own key/credits. This keeps a future edit
    from silently re-attaching a paid primary elsewhere (cf. the retired
    github-copilot/claude-opus-5 primary, which died with exhausted
    subscription credits and returned empty responses).

    One exemption (BITB-365): the self-hosted llama.cpp provider
    ("llama-cpp") serves models on local hardware at ZERO cost — a
    non-":free" id there is not billable, so the two mechanical lanes may
    run it as their per-agent primary. The exemption is provider-narrow:
    any other non-openrouter, non-free model still fails generation loudly.
    """
    zero_cost_providers = {"llama-cpp"}
    violations = []
    checked = {
        "<global>/model": config["model"],
        "<global>/small_model": config["small_model"],
    }
    for name, spec in config["agent"].items():
        if spec.get("model"):
            checked[f"{name}/model"] = spec["model"]
        for i, fb in enumerate(spec.get("fallback_models") or []):
            checked[f"{name}/fallback_models[{i}]"] = fb
    for where, model_id in checked.items():
        provider, _, model = model_id.partition("/")
        if (
            not (model.endswith(":free") or model.endswith("-free"))
            and provider != "openrouter"
            and provider not in zero_cost_providers
        ):
            violations.append(f"{where}={model_id}")
    if violations:
        raise SystemExit("Paid models must use the openrouter provider: " + ", ".join(violations))


def main():
    agents = {}
    for md in sorted(AGENTS_DIR.glob("*.md")):
        name, agent = parse_agent_md(md)
        agents[name] = agent

    # Appended after all agents are parsed so the roster is complete.
    shared = build_shared_context(agents)
    for agent in agents.values():
        agent["prompt"] = agent["prompt"] + shared

    # Builtins inherit the global model (GLM-5.3); their chain is the global
    # one: strong free tier-1, paid DeepSeek-V3.2-Exp last (BITB-279).
    builtins = {
        name: {**spec, "fallback_models": [OR_STRONG_FREE, DEEPSEEK_V3_2_EXP]}
        for name, spec in BUILTIN_AGENTS.items()
    }

    # Resolve context windows and compaction thresholds
    provider_config = PROVIDER
    context_windows = resolve_context_windows({"provider": provider_config})
    compaction_thresholds = calculate_compaction_thresholds(context_windows)

    # Inject compaction threshold into compaction agent
    if "compaction" in builtins:
        builtins["compaction"]["compaction_threshold"] = compaction_thresholds

    config = {
        "$schema": SCHEMA,
        "model": DEFAULT_MODEL,
        "small_model": DEFAULT_SMALL_MODEL,
        "plugin": PLUGIN,
        "provider": PROVIDER,
        "session": SESSION_COMPACTION,
        "agent": {
            **builtins,
            **agents,
        },
    }
    # Update compaction agent prompt if it exists in builtins
    if "compaction" in config["agent"]:
        config["agent"]["compaction"]["prompt"] = COMPACTION_AGENT_PROMPT

    enforce_openrouter_for_paid(config)
    json.dump(config, sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
