# Antigravity conventions for n8n workflows

Load this reference always when building or editing a workflow for Juan. These
rules are non-negotiable — the validator will block deploy on violations.

## Naming

**Workflow name**: `{Proyecto} - {Función}` or `{Proyecto} - {Función} v{N}` when iterating.
Existing examples in `~/Documents/Antigravity/N8N/`:
- `Caja Menor WA`
- `Gastos M&M`

**Node names**: imperative verb + object, Title Case. Never leave n8n's defaults:
- ✓ `Parse Receipt`, `Classify Expense`, `Send WA Reply`, `Write to Sheet`
- ✗ `HTTP Request1`, `Code`, `Set2`, `Function`

Validator blocks deploy if it finds auto-numbered defaults.

## Secrets — zero tolerance

- **Never** put API keys, tokens, or passwords in:
  - Node parameters (headers, body, URL query)
  - `Code` / `Function` node source
  - `Set` node values
  - `additionalFields`
- Always use one of:
  - n8n **Credentials** system — reference by `credentialId`.
  - **Environment variables**: `{{ $env.MY_KEY }}`.

The validator greps for patterns in `assets/secret-patterns.txt`:
- Anthropic: `sk-ant-api03-...`
- OpenAI: `sk-...`
- Google: `AIza...`
- GitHub: `ghp_...`, `gho_...`
- Slack: `xoxb-`, `xoxp-`, etc.
- Hardcoded `Authorization: Bearer <token>` headers
- AWS secret access keys
- PEM private key blocks

If a match is found → deploy is blocked with the pattern name.

## Backup before modify (hard rule)

`deploy_workflow.py --id <id>` and `diff_workflow.py --id <id>` **always**:
1. Fetch current workflow from the server.
2. Write to `backups/<id>.<ISO-ts>.bak.json`.
3. Then apply the update.

If the backup write fails → the update is aborted. No exceptions.

## Rollback

```
python3 scripts/restore_backup.py --id <id>            # newest backup
python3 scripts/restore_backup.py --id <id> --backup <path>
```

## Error branches

Every workflow with more than 2 nodes must have:
- An `Error Trigger` node (separate entry point), OR
- `continueOnFail: true` on critical nodes with an error branch into a log/notify node.

Validator warns (not blocks) if missing — Claude should still add one unless Juan
explicitly opts out for a trivial flow.

## Logging

Long-running or scheduled flows should have an initial `Set` node named `Init Log`
that records: `{ run_id, started_at, trigger_source, version }`. Final node appends
the outcome. This matches the observability pattern in Juan's existing flows.

## Credentials mapping

When Claude proposes a flow that needs credentials, **never** invent credential IDs.
List them by name and ask Juan which existing credential to use or to create one
manually in the n8n UI. Then ask for the ID to splice in.

## Activation

After successful deploy + test:
- Scheduled / webhook-triggered flows → can be activated.
- Manual-only flows → leave inactive.

Use `--activate` flag on `deploy_workflow.py` explicitly; never auto-activate.

## Commit convention

When committing updated JSON under `~/Documents/Antigravity/N8N/`:
```
git commit -m "n8n: <flow name> — <what changed and why>"
```
Examples:
- `n8n: Caja Menor WA — add retry on Evolution API timeout`
- `n8n: Gastos M&M — switch from GPT-4o to Haiku for cost`
