# Usage Metrics Service — Technical Exercise (45 minutes)

Welcome! Read this whole file before writing any code (~3 minutes).

## Setup (do this first)

1. Confirm you can run code locally in your language of choice.
2. If using the Python starter: `pip install fastapi uvicorn`, then `uvicorn app:app --reload` and check http://127.0.0.1:8000/health returns `{"ok": true}`.
3. Open `data/events.csv` and have a look at it before coding.
4. Have your AI coding assistant ready if you plan to use one (see "AI tools" below).

## The scenario

You're joining a small startup. Customers generate subscription billing
events, which land in `data/events.csv`. It's real-world data, so some
rows are malformed. Build a small service over it.

The starter scaffold (`app.py`, Python/FastAPI) is optional — modify it,
or discard it and use any language/framework you're fastest in.

## Data Validation policy

1. The CSV must have exactly the seven documented headers. Every field is
   mandatory. A row containing a missing or blank value is rejected and retained
   in the rejection log.
2. If two rows have the same normalized value for every field, accept the first
   and reject the later row as `exact_duplicate`.
3. The five-field unique key is `event_id`, `customer_id`, `event_type`, `plan`,
   and `timestamp`. If a later row has the same key but different non-key data,
   reject it as `duplicate_unique_key`. The first valid row wins.
4. Normalize monetary values to USD using deterministic, exercise-only static
   rates: USD 1.00, GBP 1.27, and EUR 1.09. Reject unsupported currencies.
   Production code should use versioned rates from a trusted source and retain
   original monetary values.
5. `amount` must be decimal-compatible and `timestamp` must be valid ISO-8601.
   Leading/trailing whitespace is removed from all fields before validation.
   Casting failures are rejected with a specific reason.
6. Rejected rows are never added to the accepted event collection. Their row
   number, raw contents, and rejection reason are retained for reporting.

### Ingestion and idempotency

Successful ingestions, accepted events, and rejected rows are held in memory.
For this exercise, a source file is identified by its basename, as requested.
A later attempt to ingest the same filename in the same running process is
rejected with a generic error and cannot double-count events.

Repeat detection uses the Strategy pattern through the
`RepeatIngestionCheckStrategy` protocol. `FilenameRepeatCheckStrategy` is the
current implementation; a content-hash, source-aware, or externally backed
strategy can be supplied to `InMemoryIngestionStore` without changing ingestion
logic.

Filename-only identity is intentionally a temporary rule: unrelated files can
share a name, while changed contents can reuse one. A production version should
normally use a content hash (and optionally a source/tenant identifier) as the
idempotency key.

Because storage is intentionally in-memory, accepted events and ingestion
history are lost when the process stops. Idempotency therefore applies only
within one process lifetime; multiple workers would also have independent
state. Durable or distributed idempotency would require an external store.

Ingestion runs at API startup. Its report is printed to stdout and is also
available at `GET /ingestions/latest`. It can be run directly with:

```bash
python3 app.py data/events.csv
```

## Requirements (in priority order)

1. **Ingest & validate.** Load the CSV. Decide and apply a sane validation
   policy for malformed rows. Report how many rows were accepted vs
   rejected, and why (stdout, log, or an endpoint — your call).

2. **`GET /metrics/summary?month=YYYY-MM`** → JSON with at least:
   - `active_customers` — sorted list of customer IDs with ≥1 accepted event
     that month
   - `revenue` — sum of the normalized USD amounts of all accepted events that
     month, including zero and negative amounts
   - `events_processed` — number of accepted events that month

3. **`GET /customers/{id}/timeline`** → that customer's accepted events, oldest
   first. An unknown customer returns an empty list.

4. **Idempotent ingestion.** Running ingestion twice must not double-count.

Working software beats complete software: a solid #1 and #2 beats a
shaky attempt at all four. If you're unsure about a data decision, make
a reasonable call, write it down, and move on — flag it out loud.

## AI tools — allowed and encouraged

You may use Claude Code, Copilot, Cursor, ChatGPT or similar throughout.
How you work with them is part of the assessment, so:

**Please save your prompting session(s)** so we can review them together:

- **Claude Code:** the session is saved automatically — don't delete it;
  we'll replay it with `claude --resume`. Alternatively run `/export` at
  the end to save a transcript.
- **Cursor / Copilot Chat:** keep the chat panel open; don't clear the
  conversation. If the tool has an export option, export to a file at the end.
- **ChatGPT / Claude web:** just keep the conversation — share the link
  or scroll through it with us afterwards.
- If all else fails: screenshots or copy-paste the conversation into
  `PROMPTS.md` in the repo before we wrap up.

We're not judging *whether* you used AI or how much — we're interested in
how you direct it, verify its output, and correct it. Use it exactly the
way you would on the job.

## Ground rules

- Think out loud — your reasoning matters as much as the result.
- Tests are welcome but not required; be ready to demonstrate
  correctness somehow (a test, a hand-checked number, a demo).
- Ask questions at any point. Pushing back on the spec is allowed.

## Wrap-up checklist (last 2 minutes)

- [ ] Code runs; you can demo the endpoints
- [ ] Your data-validation policy is written down somewhere
- [ ] Your revenue definition is documented
- [ ] AI session saved / exportable (see above)
