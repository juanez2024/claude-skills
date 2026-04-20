---
name: synta-n8n
description: Use when building, editing, validating, deploying, testing, or debugging n8n workflows. Local replica of Synta for Juan — uses n8n-mcp for node catalog queries, calls 17 deterministic Python scripts for deploy/test/inspect/self-heal/autofix/search/diff against n8n.eliana-zaia.com. Triggers on "n8n", "workflow", "flow n8n", any .json under ~/Documents/Antigravity/N8N/, or any reference to Caja Menor WA / Gastos M&M / Facturas OCR / Corridas. Enforces Antigravity conventions, blocks secret leaks, computes per-execution cost, maps remote↔local JSONs, and follows a 9-step lifecycle with 5-iter self-heal cap.
---

# synta-n8n — n8n workflow builder for Claude

Feature-parity-plus replica of [Synta](https://synta.io). Uses the [n8n-mcp](https://github.com/czlonkowski/n8n-mcp) community MCP for the node catalog and 17 deterministic Python scripts for everything else.

## When to use

- Build, edit, or validate an n8n workflow.
- Deploy / activate against Juan's instance.
- Test with pindata; analyze executions.
- Self-heal failures (LLM-guided, capped at 5 iterations).
- Run autofix for common errors (0 tokens, fully deterministic).
- Estimate per-execution cost before deploying an LLM-heavy flow.

## Prerequisites (one-time)

1. `config.env` with `N8N_URL` + `N8N_API_KEY`, permissions 600 (copy from `config.example.env`).
2. `n8n-mcp` registered in Claude Code (`claude mcp list` → `✓ Connected`).
3. Python 3 with `requests` and `jsonschema`.

`bash ~/.claude/skills/synta-n8n/install.sh` does 1-3 idempotently.

## Lifecycle (9 steps, mandatory order)

| # | Step | How | Cost |
|---|---|---|---|
| 1 | UNDERSTAND | brief or `list_workflows.py` / `workflow_file_map.py --sync-status` | low |
| 2 | DISCOVER | `mcp__n8n-mcp__search_nodes` + `get_node` (summary) | low |
| 3 | PLAN | 5-10 line plan; show Juan if non-trivial | med |
| 4 | GENERATE | write JSON or diff ops (17 types available) | high |
| 5 | VALIDATE | `validate_workflow.py` (+ `mcp__n8n-mcp__validate_workflow`) | **[0-tok]** |
| 6 | DEPLOY | `deploy_workflow.py` (auto-backup) | **[0-tok]** |
| 7 | TEST | `test_run.py` + pindata via `pindata.py` | **[0-tok]** |
| 8 | SELF-HEAL | `self_heal.py` → propose fix → `diff_workflow.py` / `autofix_workflow.py` → re-test | med/iter |
| 9 | COMMIT | `workflow_file_map.py --pull` → git commit | **[0-tok]** |

Full detail: [`references/workflow-lifecycle.md`](references/workflow-lifecycle.md).

## Hard rules

1. Never deploy without local `validate_workflow.py` passing.
2. Never embed secrets — `assets/secret-patterns.txt` regex blocks deploy on match.
3. Always backup before PATCH (scripts do this automatically; abort if backup fails).
4. Always pindata in test during dev — unpin only for final prod test.
5. Self-heal capped at 5 iterations. Escalate with full diagnostic.

## Reference docs (load on demand)

| File | Load when |
|---|---|
| [`workflow-lifecycle.md`](references/workflow-lifecycle.md) | Always |
| [`antigravity-conventions.md`](references/antigravity-conventions.md) | Always |
| [`mcp-tools.md`](references/mcp-tools.md) | Need catalog / templates / docs via `n8n-mcp` |
| [`ai-efficiency-patterns.md`](references/ai-efficiency-patterns.md) | Flow contains any LLM / Agent node |
| [`partial-update-ops.md`](references/partial-update-ops.md) | Editing an existing workflow |
| [`common-patterns.md`](references/common-patterns.md) | Generating a new workflow |
| [`self-healing-loop.md`](references/self-healing-loop.md) | Execution failed, about to iterate |

## Scripts (17 Python, 0-token unless noted)

All under `~/.claude/skills/synta-n8n/scripts/`. Invoke via Bash.

**Core lifecycle**
| Script | Purpose |
|---|---|
| `n8n_api.py` | Shared REST client (imported by all others) |
| `list_workflows.py` | List / filter workflows |
| `validate_workflow.py` | Schema + connections + **secret grep** (local, 0-tok) |
| `deploy_workflow.py` | Create (POST) or update (PUT with auto-backup) |
| `test_run.py` | Trigger webhook + `--show-last` to read result |
| `inspect_execution.py` | Node-by-node I/O + error summary |

**Editing & fixing**
| Script | Purpose |
|---|---|
| `diff_workflow.py` | Partial update — **19 op types** (add/remove/rename/duplicate/move/disable/enable node, connections, params, credential swap, retry/continueOnFail, sticky notes, pindata) |
| `autofix_workflow.py` | 0-token deterministic fixes: orphan connections, dup ids, missing typeVersion, dangling targets, generic-name warnings |
| `search_workflow.py` | AST-style search: by type, name, param regex, credential, model, disabled flag |

**Reliability**
| Script | Purpose |
|---|---|
| `self_heal.py` | Iteration orchestrator (state, check, max 5, reset) |
| `restore_backup.py` | Rollback to any `.bak` |
| `delete_workflow.py` | Delete with mandatory backup + `DELETE` type-to-confirm |

**Testing**
| Script | Purpose |
|---|---|
| `pindata.py` | Set / list / clear pindata via API (no UI needed) |

**Credentials**
| Script | Purpose |
|---|---|
| `manage_credentials.py` | Schema lookup + create + delete. Filters data to schema fields; safe POST. |

**Unique value-adds (Synta does not have)**
| Script | Purpose |
|---|---|
| `cost_report.py` | Estimate USD per execution from LLM nodes; sample real executions for actuals. Prices in `assets/model-prices.json` (editable). |
| `workflow_file_map.py` | Auto-map remote ↔ local `~/Documents/Antigravity/N8N/*.json`. Supports `--pull`, `--push`, `--sync-status`. |
| `bulk_executions.py` | `--analyze` (top errors + failing nodes), `--stats` (success rate, avg duration), `--retry-via-webhook` (replay failures). |

## n8n-mcp tools (load via MCP)

Call directly by their MCP name (no Bash):

- `mcp__n8n-mcp__search_nodes`
- `mcp__n8n-mcp__get_node`
- `mcp__n8n-mcp__validate_node`
- `mcp__n8n-mcp__validate_workflow`
- `mcp__n8n-mcp__search_templates`
- `mcp__n8n-mcp__get_template`
- `mcp__n8n-mcp__tools_documentation`

Details + usage conventions in [`references/mcp-tools.md`](references/mcp-tools.md).

## Efficiency posture (≥ Synta)

- This `SKILL.md` is the only file loaded by default.
- 7 reference docs load on demand; each has a "Load when" trigger.
- 17 scripts do mechanical work. LLM reasons only at steps 1, 3, 4, 8.
- Prefer `diff_workflow.py` over full PUT (smaller payload).
- Prefer `mcp__n8n-mcp__get_node` at `level=summary` over `raw`.
- Prefer `autofix_workflow.py --apply` (0-tok) before self-heal (costs tokens per iter).
- Stable references are prompt-cache friendly across turns in the same session.
