"""
Static wiring guards for the iOS launch variables (BITB-539).

Next.js inlines NEXT_PUBLIC_* at build time, so each variable only reaches a
built frontend if every layer forwards it (same layers as
test_donate_url_wiring.py).
"""

from pathlib import Path

import pytest
import yaml

_REPO_ROOT = Path(__file__).resolve().parents[2]
_VARS = ["NEXT_PUBLIC_APP_STORE_URL", "NEXT_PUBLIC_APP_LAUNCH_BANNER_UNTIL"]


def _text(name: str) -> str:
    return (_REPO_ROOT / name).read_text()


@pytest.mark.parametrize("var", _VARS)
def test_variable_reaches_the_built_frontend(var):
    dockerfile = _text("frontend/Dockerfile")
    arg = dockerfile.index(f"ARG {var}=")
    env = dockerfile.index(f"ENV {var}=${{{var}}}")
    assert arg < env < dockerfile.index("RUN npm run build")

    workflow = _text(".github/workflows/azure-deploy.yml")
    assert f"{var}=${{{{ vars.{var} }}}}" in workflow

    local = yaml.safe_load(_text("docker-compose.yml"))["services"]["frontend"]
    assert var in {entry.partition("=")[0] for entry in local["environment"]}

    for compose in ("docker-compose.dev.yml", "docker-compose.prod.yml"):
        build = yaml.safe_load(_text(compose))["services"]["frontend"]["build"]
        assert var in build["args"]

    manifest = yaml.safe_load(_text("scripts/env-manifest.yaml"))
    assert manifest["variables"][var]["required_in"] == "local"
