---
name: full-stack-tester
description: >
  Autonomous full-stack testing skill for web applications. Use this skill whenever you need to verify
  that a web app works correctly — after deploying, after fixing bugs, before delivering to a client,
  or when a user reports issues. Triggers on: "test this", "verify it works", "run tests", "check for bugs",
  "does it work?", "probe the app", "QA this", "smoke test", "validate the deploy", "check all flows",
  "find bugs", "run regression", or any request to verify functionality of a web application.
  Also use proactively after any deploy or significant code change — don't wait to be asked.
---

# Full-Stack Tester

Autonomous testing skill that thinks like a QA engineer trying to break things. You don't just check if things load — you probe every flow, try invalid inputs, verify edge cases, and confirm the full user journey works end-to-end.

## Philosophy

**Think like an adversarial user.** A real user will click the wrong button, submit empty forms, upload the wrong file type, refresh mid-transaction, and use the app in ways nobody anticipated. Your job is to simulate all of that before they do.

**Test behavior, not just status codes.** A 200 response means nothing if the data inside is wrong. A button that renders means nothing if clicking it does nothing. Always verify the actual outcome.

**Flujos alternos matter more than happy paths.** The happy path usually works because developers tested it while building. The bugs live in the alternative flows — what happens when you cancel, go back, submit twice, leave a field empty, or use special characters.

## Test Hierarchy

Run tests in this order. Each level builds confidence for the next.

### Level 1: Infrastructure Smoke (30 seconds)
Quick checks that the system is alive:

```
1. Health endpoint responds (GET /api/health → 200)
2. Frontend loads (GET / → 200 or redirect to login)
3. Database connected (any query returns data)
4. Auth works (login flow doesn't crash)
5. Key services reachable (storage, email gateway, external APIs)
```

How to test: SSH to server, `docker exec` or `curl` from inside the container network.

### Level 2: API Contract Tests (2-5 minutes)
Every endpoint responds with the correct shape:

```
For each endpoint:
  1. Call with valid data → verify status code + response shape
  2. Call with missing required field → verify 400/422
  3. Call with invalid type → verify rejection
  4. Call with extra fields → verify behavior (reject or ignore)
  5. Verify response has all expected fields with correct types
```

**Response shape validation pattern:**
```python
# Don't just check status — verify the actual data
r = httpx.get(url + "/api/imports/")
assert r.status_code == 200
data = r.json()
assert "data" in data  # has data key
assert isinstance(data["data"], list)  # is array
if data["data"]:
    item = data["data"][0]
    assert "id" in item      # required field exists
    assert "codigo" in item   # required field exists
    assert isinstance(item["id"], str)  # correct type
```

### Level 3: CRUD Flow Tests (5-10 minutes)
Full create-read-update-delete cycle for each entity:

```
1. CREATE with valid data → verify 201 + returned object
2. READ the created object → verify it matches
3. UPDATE a field → verify change persisted
4. LIST → verify created object appears
5. DELETE → verify 204
6. READ again → verify 404
7. Verify CASCADE: deleting parent deletes children
```

### Level 4: Business Logic Tests (5-10 minutes)
Domain-specific rules that make the app valuable:

```
- Calculations are correct (totals, percentages, conversions)
- State machines work (valid transitions succeed, invalid ones fail)
- Auto-generation triggers fire (creating X auto-creates Y)
- Aggregations return correct numbers (sums, averages, counts)
- Filters actually filter (not just return everything)
- Permissions work (unauthorized users get 403)
```

### Level 5: Edge Cases & Adversarial Inputs (5-10 minutes)
Try to break things:

```
Numeric fields:
  - 0, -1, 999999999, 0.001, NaN, Infinity
  - String where number expected

Text fields:
  - Empty string, spaces only, single char
  - Very long string (10000 chars)
  - Special chars: <script>alert(1)</script>
  - Unicode: emojis, CJK, RTL text
  - SQL injection: '; DROP TABLE users; --

Dates:
  - Past date, far future date, invalid date (Feb 30)
  - Empty, null, wrong format

Files:
  - Correct type + size → success
  - Wrong type (.exe when .pdf expected) → rejected
  - Oversized file → rejected
  - Empty file (0 bytes) → handled gracefully
  - No file when required → error message

Pagination:
  - page=0 (should reject or default to 1)
  - page=999999 (empty result, not crash)
  - limit=0, limit=-1, limit=10000
```

### Level 6: UI Flow Tests (5-15 minutes)
Full user journeys through the browser:

```
For each critical flow:
  1. Navigate to the page
  2. Verify it loaded (check for key elements)
  3. Interact with controls (click buttons, fill forms, select options)
  4. Verify the action completed (toast message, redirect, data changed)
  5. Verify side effects (other pages updated, related data changed)
```

**Testing strategy by tool availability:**

If Chrome browser tools available:
  - Navigate, screenshot, click, type, read DOM
  - Use JavaScript execution for React/complex components
  - Verify visual state (elements visible, correct text)

If only API access:
  - Call endpoints from the browser context using fetch()
  - This tests the full auth chain (cookies, CSRF, proxy)
  - Verify responses match what the UI would display

If only SSH/server access:
  - Use docker exec + python/curl inside containers
  - Test API directly against backend
  - Verify database state after operations

### Level 7: Flujos Alternos (Alternative Flows)
These are where the real bugs hide. For every feature, ask:

```
WHAT IF the user...
  - Cancels mid-operation?
  - Submits the same form twice rapidly?
  - Goes back after submitting?
  - Refreshes during a multi-step process?
  - Opens the same form in two tabs?
  - Has no data yet (empty states)?
  - Has 1000 records (performance)?
  - Is on a different role (permissions)?
  - Loses internet mid-action?

WHAT IF the system...
  - Returns an empty array instead of null?
  - Returns a different response shape than expected?
  - Times out on a slow query?
  - Has stale cache data?
  - Has a constraint violation in the DB?
```

## Execution Patterns

### Pattern A: API Tests via Server (most reliable)
```bash
SSH_KEY=path/to/key
ssh -i $SSH_KEY user@server '
docker exec container_name python3 -c "
import httpx, os
url = os.environ[\"API_URL\"]
key = os.environ[\"API_KEY\"]
h = {\"Authorization\": \"Bearer \" + key, \"Content-Type\": \"application/json\"}

# Test here
r = httpx.get(url + \"/endpoint\", headers=h)
print(\"PASS\" if r.status_code == 200 else \"FAIL\", r.status_code)
"'
```

### Pattern B: API Tests via Browser fetch (tests full auth chain)
```javascript
// Run in Chrome browser tools (javascript_tool)
(async () => {
  const results = [];
  
  // Test endpoint
  const r = await fetch('/api/proxy/endpoint', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({field: 'value'})
  });
  const data = await r.json();
  results.push(r.ok ? 'PASS: endpoint works' : 'FAIL: ' + r.status);
  
  return results.join('\n');
})()
```

### Pattern C: UI Tests via Chrome
```
1. Navigate to URL
2. Wait for load
3. Screenshot to see current state
4. Interact (click, type, select)
5. Wait for response
6. Screenshot to verify result
7. Read DOM/console for errors
```

### Pattern D: File Upload Test
```javascript
// Create test file in browser and upload
const blob = new Blob(['test content'], {type: 'application/pdf'});
const fd = new FormData();
fd.append('file', blob, 'test.pdf');
const r = await fetch('/api/uploads/endpoint', { method: 'POST', body: fd });
// Verify: status, returned URL, file accessible
```

## Report Format

After running all tests, produce a clear report:

```
## Test Results — [App Name] — [Date]

### Summary
- Total: X tests
- Passed: X ✅
- Failed: X ❌  
- Warnings: X ⚠️

### Level 1: Infrastructure ✅
- Health: 200 OK
- Frontend: loads
- Database: connected

### Level 2: API Contracts
- GET /api/endpoint ✅ (200, shape valid)
- POST /api/endpoint ✅ (201, creates correctly)
- POST /api/endpoint with missing field ✅ (422, rejects)
- POST /api/endpoint with invalid type ✅ (400, rejects)

### Level 3: CRUD Flows
- Create + Read + Update + Delete cycle ✅
- Cascade delete ✅

### Level 4: Business Logic
- Calculation: 500 × $50 = $25,000 ✅
- Auto-generation: import → 30 stages + 10 docs ✅
- State machine: ACTIVA → COMPLETADA ✅

### Level 5: Edge Cases
- Quantity = 0 rejected ✅
- Price < 0 rejected ✅
- Invalid status rejected ✅
- Invalid severity rejected ✅

### Level 6: UI Flows
- Login → Kanban ✅
- Create import with products ✅
- Edit datos → save ✅

### Level 7: Flujos Alternos
- Empty state handling ✅
- Tab Costos with 0 products ✅

### Bugs Found
1. [FIXED] TabCostos crashed — expected array, got object
2. [FIXED] Storage rejected text/plain — MIME types too restrictive

### Recommendations
- WhatsApp delivery requires active session
- Old imports don't have auto-generated docs (trigger only fires on new)
```

## Key Principles

1. **Never trust the report — verify the code.** If a subagent says "it works", check the actual response.
2. **Test the shape, not just the status.** A 200 with wrong data is worse than a 500.
3. **Empty states are features.** Every page must handle zero data gracefully.
4. **Test after every deploy.** Not tomorrow. Now.
5. **Edge cases first.** The happy path works. Find what doesn't.
6. **Flujos alternos are gold.** Cancel, back, refresh, double-submit — that's where bugs live.
7. **Production tests are non-negotiable.** Staging is not production. Test in prod (carefully, with cleanup).
8. **Document every bug found and fixed.** The report is the proof that it works.
9. **Clean up after yourself.** Delete test data. Revert test changes. Leave no trace.
10. **Be honest.** If you can't test something, say so. Don't fake a PASS.
