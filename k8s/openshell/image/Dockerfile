# syntax=docker/dockerfile:1
# Sandbox image for the OpenShell trial (BITB-466): OpenCode 2 plus the tools a small
# change in this repo needs. OpenShell runs it as UID 1000 with /sandbox as HOME.
FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

ARG OPENCODE_VERSION=2.6.7
# The npm plugin in the repository's opencode.json; scripts/test_openshell_opencode.py compares them.
ARG OPENCODE_PLUGIN=opencode-runtime-fallback@0.3.1
ARG GH_VERSION=2.96.0
ARG GH_SHA256=83d5c2ccad5498f58bf6368acb1ab32588cf43ab3a4b1c301bf36328b1c8bd60
ARG UV_VERSION=0.11.32
ARG UV_SHA256=aab924fd522efd06f1c5f3b93a243864fc453132c94b2dc49f1371b528a4b967
ARG PYTHON_VERSION=3.14.6

# hadolint ignore=DL3008
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates curl git jq less make procps ripgrep \
    && rm -rf /var/lib/apt/lists/*

RUN curl -fsSL -o /tmp/gh.tar.gz \
        "https://github.com/cli/cli/releases/download/v${GH_VERSION}/gh_${GH_VERSION}_linux_amd64.tar.gz" \
    && echo "${GH_SHA256}  /tmp/gh.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/gh.tar.gz -C /usr/local --strip-components=1 "gh_${GH_VERSION}_linux_amd64/bin/gh" \
    && rm /tmp/gh.tar.gz \
    && npm install -g "@opencode/cli@${OPENCODE_VERSION}" \
    && npm cache clean --force \
    && opencode --version \
    && gh --version

# OpenCode downloads npm plugins on first use, and the sandbox refuses the npm registry (BITB-521).
# OpenCode itself fills the cache here, so the layout is the one it looks for. Under /usr because
# the sandbox can read that; linked into ~/.cache/opencode/npm below and by opencode.sh.
RUN HOME=/tmp/plugin-home opencode plugin add "${OPENCODE_PLUGIN}" \
    && mv /tmp/plugin-home/.cache/opencode/npm /usr/local/share/opencode-plugins \
    && test -d "/usr/local/share/opencode-plugins/${OPENCODE_PLUGIN}" \
    && chmod -R a+rX,go-w /usr/local/share/opencode-plugins \
    && rm -rf /tmp/plugin-home

# Python 3.14 (Debian bookworm ships 3.11) as a self-contained build, with `python3` first on PATH.
# uv is only the installer: it is removed again, so the sandbox has no way to reach an index.
# Everything lives under /usr/local: the sandbox's filesystem policy makes /usr readable (and
# nothing else outside /sandbox and /tmp), so /opt would be inaccessible there.
RUN curl -fsSL -o /tmp/uv.tar.gz \
        "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/uv-x86_64-unknown-linux-gnu.tar.gz" \
    && echo "${UV_SHA256}  /tmp/uv.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/uv.tar.gz -C /tmp \
    && UV_PYTHON_INSTALL_DIR=/usr/local/python /tmp/uv-x86_64-unknown-linux-gnu/uv python install "${PYTHON_VERSION}" \
    && ln -s "$(ls -d /usr/local/python/cpython-${PYTHON_VERSION}-*/bin/python3.14)" /usr/local/bin/python3.14 \
    && ln -s python3.14 /usr/local/bin/python3 \
    && ln -s python3.14 /usr/local/bin/python \
    && rm -rf /tmp/uv.tar.gz /tmp/uv-x86_64-unknown-linux-gnu \
    && python3 --version

# Offline package store: wheels for api/requirements-dev.txt plus the tools `make setup-dev` installs
# unpinned (dev-tools.txt). The inputs are copies, kept identical to the originals by
# api/tests/test_openshell_image_inputs.py. A source-only package fails the build: no compiler here.
COPY requirements.txt requirements-dev.txt dev-tools.txt /usr/local/share/sandbox-inputs/
RUN python3 -m pip download --no-cache-dir --only-binary=:all: -d /usr/local/share/wheelhouse \
        -r /usr/local/share/sandbox-inputs/requirements-dev.txt \
        -r /usr/local/share/sandbox-inputs/dev-tools.txt

# Environments for the pre-commit hooks, prepared now because the sandbox cannot clone hook
# repositories. Keyed by repository, revision and dependencies, so they are valid for the repository's
# .pre-commit-config.yaml as long as it equals this copy. Needs the network at build time only.
# The cache stays root-owned: /usr is read-only in the sandbox, and pre-commit then opens it read-only.
# Exec sessions do not see ENV, so the default cache location is a link to it.
COPY pre-commit-config.yaml /usr/local/share/sandbox-inputs/pre-commit-config.yaml
ENV PRE_COMMIT_HOME=/usr/local/share/pre-commit-cache
RUN python3 -m venv /tmp/bootstrap \
    && /tmp/bootstrap/bin/pip install --no-cache-dir -q --no-index --find-links /usr/local/share/wheelhouse pre-commit \
    && git init -q /tmp/hooks-repo \
    && cp /usr/local/share/sandbox-inputs/pre-commit-config.yaml /tmp/hooks-repo/.pre-commit-config.yaml
WORKDIR /tmp/hooks-repo
# pre-commit creates its database and repository directories private to the building user (root).
RUN PATH="/tmp/bootstrap/bin:${PATH}" pre-commit install-hooks \
    && chmod -R a+rX,go-w "${PRE_COMMIT_HOME}" \
    && rm -rf /tmp/bootstrap /tmp/hooks-repo
WORKDIR /

# From here on pip never looks at an index, as in the sandbox. A config file, not ENV: `openshell
# sandbox exec` sessions do not inherit the image environment. Written last: the hook builds above
# need the index.
RUN printf '[global]\nno-index = true\nfind-links = /usr/local/share/wheelhouse\ndisable-pip-version-check = true\n' > /etc/pip.conf \
    && install -d -o 1000 -g 1000 -m 0700 /sandbox

ENV HOME=/sandbox
WORKDIR /sandbox
RUN install -d -o 1000 -g 1000 /sandbox/.cache /sandbox/.cache/opencode /sandbox/.cache/opencode/npm \
    && ln -s "/usr/local/share/opencode-plugins/${OPENCODE_PLUGIN}" /sandbox/.cache/opencode/npm/ \
    && chown -h 1000:1000 "/sandbox/.cache/opencode/npm/${OPENCODE_PLUGIN}" \
    && ln -s "${PRE_COMMIT_HOME}" /sandbox/.cache/pre-commit \
    && chown -h 1000:1000 /sandbox/.cache/pre-commit
USER 1000:1000

# Proof, as the sandbox user, from the package store alone and with a clean environment, as in an
# exec session: what `make venv` and `make setup-dev` install, then the tools and the pre-commit
# hooks of both stages (a closed proxy, so any network use fails). detect-secrets (needs the
# repository's baseline), eslint (needs frontend/node_modules) and az-lint (needs scripts/) are
# skipped: the sample repository has none of their inputs.
# hadolint ignore=SC2016
RUN env -i HOME=/sandbox PATH="${PATH}" HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 \
        SKIP=detect-secrets,eslint,az-lint bash -ec ' \
        python3 -m venv /tmp/proof \
        && /tmp/proof/bin/pip install --no-cache-dir -q -r /usr/local/share/sandbox-inputs/requirements-dev.txt \
        && /tmp/proof/bin/pip install --no-cache-dir -q -r /usr/local/share/sandbox-inputs/dev-tools.txt \
        && for tool in pytest ruff black mypy bandit pre-commit; do "/tmp/proof/bin/${tool}" --version; done \
        && git init -q /tmp/proof-repo \
        && cp /usr/local/share/sandbox-inputs/pre-commit-config.yaml /tmp/proof-repo/.pre-commit-config.yaml \
        && mkdir /tmp/proof-repo/api \
        && printf "x = 1\n" > /tmp/proof-repo/api/proof.py \
        && git -C /tmp/proof-repo add -A \
        && cd /tmp/proof-repo \
        && PATH="/tmp/proof/bin:${PATH}" pre-commit run --files api/proof.py \
        && PATH="/tmp/proof/bin:${PATH}" pre-commit run --hook-stage pre-push --files api/proof.py' \
    && rm -rf /tmp/proof /tmp/proof-repo

# Proof that the plugin starts from the image alone, under the same conditions: it writes its log
# line only once it is initialised. The model call itself cannot work here, so its result is ignored.
# hadolint ignore=SC2016
RUN env -i HOME=/sandbox PATH="${PATH}" PLUGIN="${OPENCODE_PLUGIN}" npm_config_registry=http://127.0.0.1:9 \
        HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 bash -c ' \
        mkdir /tmp/plugin-proof && cd /tmp/plugin-proof \
        && printf "{\"plugin\": [\"%s\"]}" "${PLUGIN}" > opencode.json || exit 1; \
        timeout 60 opencode run --standalone hi > out.txt 2>&1 & \
        for _ in $(seq 1 60); do \
            if grep -qs "plugin initialized" /sandbox/.config/opencode/opencode-fallback.log; then ok=1; break; fi; \
            sleep 1; \
        done; \
        kill %1 2>/dev/null; wait; \
        if [ -z "${ok:-}" ]; then \
            echo "${PLUGIN} did not start offline" >&2; \
            cat out.txt /sandbox/.local/share/opencode/log/*.log >&2; \
            exit 1; \
        fi' \
    && rm -rf /tmp/plugin-proof /sandbox/.config/opencode /sandbox/.local/share/opencode /sandbox/.local/state/opencode
