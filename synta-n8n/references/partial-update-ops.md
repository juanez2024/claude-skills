# Partial update operations

Load this when EDITING an existing workflow. Prefer ops over full JSON rewrite:
- Smaller payload (tokens)
- Safer (only the intended change)
- Smaller diff in git history

Invoke via:
```
python3 scripts/diff_workflow.py --id <id> --ops ops.json --force
# or inline:
python3 scripts/diff_workflow.py --id <id> --op-json '{"op":"...","...":"..."}' --force
```

The script fetches current state, applies ops in order, validates, then PUTs.
Backup is automatic.

## Operations reference

### add_node
```json
{
  "op": "add_node",
  "node": {
    "id": "uuid-or-random",
    "name": "New Node",
    "type": "n8n-nodes-base.set",
    "typeVersion": 3,
    "position": [600, 300],
    "parameters": {}
  }
}
```

### remove_node
Removes the node AND all connections to/from it.
```json
{"op": "remove_node", "name": "Old Node"}
```

### rename_node
Renames the node AND updates all connections.
```json
{"op": "rename_node", "from": "Webhook", "to": "Stripe Webhook"}
```

### update_node_parameters
Merges keys into `parameters`. Existing keys not mentioned are preserved.
```json
{
  "op": "update_node_parameters",
  "name": "Classify Expense",
  "parameters": {"temperature": 0, "maxTokens": 500}
}
```

### replace_node_parameters
Replaces the entire `parameters` object.
```json
{
  "op": "replace_node_parameters",
  "name": "HTTP Call",
  "parameters": {"url": "https://new.example.com", "method": "POST"}
}
```

### set_node_field
Sets a top-level field on the node (e.g. `disabled`, `notes`, `continueOnFail`).
```json
{"op": "set_node_field", "name": "HTTP Call", "field": "continueOnFail", "value": true}
```

### add_connection
```json
{
  "op": "add_connection",
  "source": "Webhook",
  "target": "Parse Message",
  "source_output": "main",
  "output_index": 0,
  "input_index": 0
}
```

### remove_connection
```json
{"op": "remove_connection", "source": "Webhook", "target": "Parse Message"}
```

### set_settings
Merged into `workflow.settings`.
```json
{"op": "set_settings", "settings": {"saveExecutionProgress": true}}
```

### rename_workflow
```json
{"op": "rename_workflow", "name": "New Name v2"}
```

## Patterns

**Add a retry branch to an HTTP node**:
1. `update_node_parameters` — set `retryOnFail: true, maxTries: 3, waitBetweenTries: 2000` on the HTTP node.

**Swap LLM model (e.g., GPT-4o → Haiku)**:
1. `update_node_parameters` on the model node with the new `model` + `temperature`.
2. `update_node_parameters` on any downstream `Set` (cost log) if field names changed.

**Replace a classifier with a cheaper path**:
1. `add_node` — rule-based `Switch` node.
2. `remove_connection` — LLM classifier → downstream.
3. `add_connection` — Switch → downstream.
4. `remove_node` — old LLM classifier (only if no longer referenced).

Always validate locally before deploy — `diff_workflow.py` does this automatically.
