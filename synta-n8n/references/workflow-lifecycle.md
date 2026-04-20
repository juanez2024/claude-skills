# Workflow lifecycle — the 9 steps

Load this when starting any n8n task. Every workflow change MUST go through these
steps in order. Steps marked `[0-token]` are pure scripts; the rest consume LLM tokens.

## 1. UNDERSTAND
- Edit existing flow → `list_workflows.py --search <term>` then fetch the JSON.
- New flow → capture brief: trigger, input shape, outputs, constraints, secrets needed.

## 2. DISCOVER  `[0-token for catalog queries via n8n-mcp]`
Use the `n8n-mcp` MCP tools (installed as `n8n-mcp`) to find the right nodes:
- `search_nodes` — keyword search, returns summaries.
- `get_node` with `level=summary` (NOT `raw`) to keep token cost low.
- Only fetch full schema when you need a specific parameter you don't remember.

DO NOT grep random docs or guess node types. Types like `n8n-nodes-base.httpRequest`
are stable, but parameters change per `typeVersion`.

## 3. PLAN
Write 5-10 lines before touching JSON:
- Trigger (webhook path / schedule / manual)
- Nodes in order, with the critical param for each
- Which credentials needed (by name, not key)
- Which AI efficiency patterns apply (see `ai-efficiency-patterns.md`)
- Success path + error branch

Show this plan to Juan before generating if the flow is non-trivial.

## 4. GENERATE
- New flow: write full JSON. Use examples from `common-patterns.md`.
- Edit: prefer a diff op list over full rewrite. See `partial-update-ops.md`.
- Keep node names descriptive (no `HTTP Request1`).
- Always include error branch or `errorTrigger` for flows > 2 nodes.

## 5. VALIDATE  `[0-token]`
```
python3 scripts/validate_workflow.py <path>
```
Fails on: invalid JSON, missing fields, duplicate names, bad connections,
unbalanced `{{ }}`, embedded secrets. Fix issues locally before any network call.

## 6. DEPLOY  `[0-token]`
New:
```
python3 scripts/deploy_workflow.py <path> --force
```
Update (fetches current, saves backup, then PUTs):
```
python3 scripts/deploy_workflow.py <path> --id <workflow-id> --force
```
Never skip validation. `--force` only skips the interactive y/N prompt, not validation.

## 7. TEST  `[0-token]`
Webhook-triggered flow:
```
python3 scripts/test_run.py --id <id> --payload payload.json
```
Any flow (after external trigger fires):
```
python3 scripts/test_run.py --id <id> --show-last
```
For dev: use n8n's **pindata** feature (pin outputs of expensive nodes in the UI)
so re-runs don't burn API calls. Unpin only for the final production test.

## 8. SELF-HEAL  `[mixed]`
```
python3 scripts/self_heal.py --id <id> --state      # diagnostic for LLM
# LLM proposes fix → apply via diff_workflow.py or deploy_workflow.py
python3 scripts/test_run.py --id <id>               # re-test
python3 scripts/self_heal.py --id <id> --check     # increments iter + checks
```
Hard stop at 5 iterations (`MAX_SELF_HEAL_ITER` in env). Escalate with:
- Last execution summary
- Nodes tried + fixes attempted
- Suspected root cause

## 9. COMMIT  `[0-token]`
If the flow is tracked under `~/Documents/Antigravity/N8N/`:
- Pull the deployed JSON back via `c.get_workflow(id)` (strip readonly fields).
- Write to the local `.json` file.
- `git add N8N/<file>.json && git commit -m "n8n: <what changed and why>"`.
