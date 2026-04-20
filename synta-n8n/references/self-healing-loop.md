# Self-healing loop

Load this when an execution fails and you're about to iterate.

## The loop (manual or Claude-driven)

```
┌──► 1. python3 scripts/test_run.py --id <id>  (or --show-last)
│         └─ if success → STOP
│
│    2. python3 scripts/self_heal.py --id <id> --state
│         (prints failed_node, error_message, iter)
│
│    3. Read the error. Propose a fix.
│       Typical fixes:
│       - update_node_parameters (most common)
│       - rename_node (if name conflict)
│       - add_connection (if missing wiring)
│       - replace_node_parameters (if the whole config is wrong)
│
│    4. python3 scripts/diff_workflow.py --id <id> --op-json '...' --force
│
│    5. python3 scripts/self_heal.py --id <id> --check
│         └─ increments iter; if iter >= max, exits 2 (ESCALATE)
│
└── go to 1
```

## Hard rules

- **Max 5 iterations.** Default via `MAX_SELF_HEAL_ITER` env. Do not bypass.
- **Escalate with diagnostics.** When `self_heal.py --check` returns exit 2:
  - Summarize: workflow name, iter count, every fix tried, final error.
  - Ask Juan for guidance. Do not keep trying.
- **Reset counter manually** when switching to a different problem on the same flow:
  ```
  python3 scripts/self_heal.py --id <id> --reset
  ```

## Diagnostic quality

Before proposing a fix, confirm you have:
- The exact **error message** from the failing node
- The **node type + typeVersion** (so you're looking at the right schema)
- The **input** that produced the error (via `inspect_execution.py`)

If any of these is missing, don't guess — go back to step 2 or use `n8n-mcp get_node`
to re-check the schema.

## When NOT to self-heal

- **Auth / credential errors** → almost always a human problem (wrong key, expired token).
  Escalate immediately; don't consume iterations.
- **Rate limit errors** → wait, don't "fix". Either add exponential backoff or reduce batch.
- **Webhook URL 404** → the flow isn't active. Activate and retry (doesn't count as iter).

## Reset state

The loop state lives in `logs/self_heal_state.json`. Safe to delete if it gets confused.
