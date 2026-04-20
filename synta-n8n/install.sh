#!/usr/bin/env bash
# synta-n8n installer — idempotent. Run from the skill directory or anywhere.
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SKILL_DIR"

echo "==> synta-n8n installer"
echo "    skill dir: $SKILL_DIR"

# 1. Python deps
echo "==> checking Python deps"
python3 -c "import requests, jsonschema" 2>/dev/null || {
    echo "    installing requests + jsonschema (user)..."
    python3 -m pip install --user --quiet requests jsonschema
}
python3 -c "import requests, jsonschema" && echo "    python deps OK"

# 2. config.env
if [[ ! -f config.env ]]; then
    echo "==> no config.env found"
    cp config.example.env config.env
    chmod 600 config.env
    echo "    created config.env (600). Edit it with your N8N_API_KEY, then re-run."
    exit 2
else
    chmod 600 config.env
    # shellcheck disable=SC1091
    set +u; source config.env; set -u
    if [[ -z "${N8N_API_KEY:-}" ]]; then
        echo "==> config.env exists but N8N_API_KEY is empty"
        echo "    edit $SKILL_DIR/config.env and re-run"
        exit 2
    fi
    echo "    config.env OK (N8N_URL=$N8N_URL)"
fi

# 3. n8n-mcp check (informational — we don't auto-install)
echo "==> checking n8n-mcp MCP"
if claude mcp list 2>/dev/null | grep -q "^n8n-mcp:"; then
    echo "    n8n-mcp registered in Claude Code"
else
    cat <<EOF
    n8n-mcp is not registered in Claude Code. To install:

      claude mcp add n8n-mcp --scope user \\
        -e MCP_MODE=stdio -e LOG_LEVEL=error -e DISABLE_CONSOLE_OUTPUT=true \\
        -- npx -y n8n-mcp

    The skill works without it, but node catalog queries will be manual.
EOF
fi

# 4. Connection test
echo "==> testing n8n API connection"
if python3 -c "from scripts.n8n_api import N8nClient; import sys; sys.exit(0 if N8nClient().ping() else 1)" 2>/dev/null; then
    echo "    connection OK"
else
    echo "    connection FAILED — check N8N_URL + N8N_API_KEY in config.env"
    exit 1
fi

echo "==> done. Skill is ready."
