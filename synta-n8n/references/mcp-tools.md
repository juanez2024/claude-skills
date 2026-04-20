# n8n-mcp tool reference (call these by exact name)

Load this when you need the catalog/docs/templates. These are the tools exposed by
the `n8n-mcp` MCP server (registered in Claude Code at user scope). They live in
a different namespace than our Bash scripts — invoke them via the MCP tool
interface, not via Bash.

## Node catalog

- `mcp__n8n-mcp__search_nodes` — keyword search. Returns summaries. Use FIRST.
- `mcp__n8n-mcp__get_node` — fetch a single node's full schema. Pass `level=summary`
  unless you explicitly need every parameter's definition.
- `mcp__n8n-mcp__validate_node` — validate a node JSON against its catalog schema
  (catches wrong typeVersion, unknown parameters). Cheap, call it before deploy.

## Templates

- `mcp__n8n-mcp__search_templates` — search the 10,000+ template library by keyword
  or task.
- `mcp__n8n-mcp__get_template` — fetch the full JSON of a specific template ID.

## Documentation

- `mcp__n8n-mcp__tools_documentation` — get best-practice docs for common tasks
  (routing, retries, credentials, expressions).

## Workflow validation

- `mcp__n8n-mcp__validate_workflow` — validate a whole workflow JSON against the
  catalog. Use IN ADDITION to our local `validate_workflow.py` — they catch
  different bugs (ours catches secrets + structure, this catches schema + types).

## Resource lookups

- `ListMcpResourcesTool` / `ReadMcpResourceTool` — MCP standard tools for listing
  and reading any resources the server exposes. Rarely needed; use the specific
  tools above first.

## Usage convention

1. **Never** skip `search_nodes` when picking a node type. Copy-pasting types from
   tutorials is the #1 cause of validation failures.
2. Always pair `get_node` with `level=summary` unless Claude needs an obscure
   parameter. Summary level keeps token cost low.
3. `validate_node` + `validate_workflow` are FREE (run in the MCP server, not in
   the LLM). Call them defensively before deploying.

## When the MCP is down

`claude mcp list` → if `n8n-mcp` shows anything other than `✓ Connected`:

- The skill still works — fall back to guessing node types from
  `references/common-patterns.md` and validating after the fact.
- `install.sh` will detect and guide reconnection.
