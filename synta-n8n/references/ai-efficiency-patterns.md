# AI efficiency patterns (10 rules)

Load this reference when the workflow contains ANY LLM node (OpenAI, Anthropic,
Google AI, Ollama, the `@n8n/n8n-nodes-langchain.*` family, or any Agent node).

Each rule: rationale → how to encode in n8n JSON.

---

## 1. Small-first cascade
Route to the smallest model that passes a confidence check. Escalate only when needed.

**n8n shape**:
```
Input → LLM (Haiku/Sonnet) with structured output → IF (confidence >= 0.8)
                                                    ├─ true  → continue
                                                    └─ false → LLM (Opus) → continue
```

## 2. Deterministic before LLM
Filter / dedupe / aggregate before the LLM node. Never "let the model figure it out"
over a large array.

**n8n shape**: `Filter` / `Code` / `Aggregate` nodes immediately upstream of the LLM.

## 3. Batch, not loop-per-item
One call with N items in structured input beats N calls.

**n8n shape**: `Aggregate` (merge into array) → LLM with `response_format: json_schema`
(list of outputs) → `Split Out` (expand back to per-item).

Split batches manually if you hit context limits. 20-50 items per call is a safe default
for classification tasks.

## 4. Cache aggressive
- Long system prompts → Anthropic prompt caching (`cache_control: {type: "ephemeral"}`
  on the system block). Applies to Claude API nodes.
- Deterministic lookups (categories, exchange rates, user names) → use a `Postgres` /
  `Redis` / `Google Sheets` node, never ask the LLM.

## 5. Structured output obligatory
Set `responseFormat: json_schema` (OpenAI) or force tool-use (Anthropic) whenever the
consumer needs structured data. Eliminates regex retries on prose.

## 6. Max tokens explicit
Set `maxTokens` to the known output budget + 20% margin. Never leave default.

## 7. Pindata during dev
In n8n UI: right-click node output → "Pin data". The LLM node won't actually run until
you unpin. Use while developing or self-healing. Unpin before final production test.

## 8. Cost observability
Every LLM-containing flow ends with a `Set` node that writes:
```
{
  "model": "{{ $node['LLM'].json.usage.model }}",
  "input_tokens": {{ $node['LLM'].json.usage.input_tokens }},
  "output_tokens": {{ $node['LLM'].json.usage.output_tokens }},
  "cached_tokens": {{ $node['LLM'].json.usage.cache_read_input_tokens || 0 }},
  "ts": "{{ $now }}"
}
```
Append to a Google Sheet or log table.

## 9. Tool-use surgical
If using an Agent node: pass only the tools needed for the current step. Splitting a
10-tool agent into three 3-tool agents often cuts tokens 50% and improves reliability.

## 10. Temperature 0 for extraction
OCR, classification, parsing, JSON extraction → `temperature: 0`, `top_p: 1`.
Non-zero only when the workflow explicitly wants creative variation.

---

## Quick checklist for any LLM flow
Before deploying, confirm:
- [ ] Is there a deterministic step before the LLM that could reduce input?
- [ ] Is the smallest viable model used?
- [ ] Is there a batch opportunity I'm missing?
- [ ] Is `maxTokens` set?
- [ ] Is `temperature: 0` for non-creative tasks?
- [ ] Is there a cost-logging node at the end?
- [ ] Are long system prompts cached?
