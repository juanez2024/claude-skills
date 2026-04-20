# Common workflow patterns

Load this when GENERATING a new workflow to avoid reinventing standard shapes.
Each pattern lists: trigger → nodes → notes.

---

## Webhook → Transform → HTTP → Respond
For building APIs / receiving 3rd-party events.

```
Webhook (path: /my-hook)
  → Set (normalize fields)
  → HTTP Request (downstream service)
  → Respond to Webhook (200 + body)
```

- Webhook: `responseMode: "responseNode"` to defer response until the last node.
- Respond to Webhook at the end, with `responseCode: 200` and body from prior node.
- Error branch: `continueOnFail` on the HTTP node → error path that uses
  `Respond to Webhook` with 500 + error message.

## Schedule → Query → Loop → Notify
For periodic reports / syncs.

```
Schedule Trigger (cron)
  → Database / HTTP (fetch items)
  → Split In Batches
  → (process per item)
  → Aggregate
  → Send Notification (WA, Email, Slack)
```

- Use `Split In Batches` for controlled concurrency (1-5 typical for external APIs).
- `Aggregate` at the end to produce a single summary notification, not N pings.

## Message → Classify (LLM) → Route → Action
For chatbot-like routing.

```
Trigger (Webhook/Telegram/WhatsApp)
  → Code (extract + normalize text)
  → AI Agent (with tools) OR small LLM classifier → Switch
  → [branches: handle each intent]
```

- If only 3-4 intents → prefer small LLM (Haiku) + `Switch` over an Agent.
- If > 5 intents with tool calling → Agent, but with surgical tool list per intent.

## File upload → OCR → Extract → Persist
Your `Facturas OCR` / `Gastos M&M` pattern.

```
Trigger (Telegram/WA media message)
  → Download file (binary)
  → Vision model (OCR + structured extraction in one call)
  → Validate extracted fields (Code or IF)
  → Google Sheets (append)
  → Confirm back to user
```

- Use Vision + JSON schema in ONE call (rule 3 batch + rule 5 structured output).
- Don't split OCR from extraction — one call is cheaper and often more accurate.

## Error → Log → Notify
Every non-trivial flow should have this sibling.

```
Error Trigger  →  Set (normalize error payload)  →  Log (Sheet/DB/file)  →  Notify
```

Connect the error trigger once per workflow; it catches all node failures.

---

## Node type cheatsheet (for quick recall)

| Purpose | Type | Notes |
|---|---|---|
| HTTP call | `n8n-nodes-base.httpRequest` | v4 has retry + full auth options |
| Transform | `n8n-nodes-base.set` | v3; `keepOnlySet` to replace fully |
| Conditional | `n8n-nodes-base.if` | two outputs (true / false) |
| Multi-way | `n8n-nodes-base.switch` | rules-based, N outputs |
| Code | `n8n-nodes-base.code` | prefer over Function; has Python + JS |
| Schedule | `n8n-nodes-base.scheduleTrigger` | cron syntax |
| Webhook | `n8n-nodes-base.webhook` | remember `path` must be unique |
| Error trigger | `n8n-nodes-base.errorTrigger` | catches any node's error |
| Wait | `n8n-nodes-base.wait` | fixed, until timestamp, or webhook |
| Split items | `n8n-nodes-base.splitInBatches` | controlled concurrency |
| Aggregate | `n8n-nodes-base.aggregate` | merge array back |

For AI nodes: use `n8n-mcp` (MCP tool `search_nodes` with "langchain" or the model name).
The langchain family is under `@n8n/n8n-nodes-langchain.*`.

Always fetch real schemas via `n8n-mcp get_node` before copying a type — typeVersion
varies and copy-pasted nodes from old tutorials fail validation.
