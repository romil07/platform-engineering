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

## Requirements (in priority order)

1. **Ingest & validate.** Load the CSV. Decide and apply a sane validation
   policy for malformed rows. Report how many rows were accepted vs
   rejected, and why (stdout, log, or an endpoint — your call).

2. **`GET /metrics/summary?month=YYYY-MM`** → JSON with at least:
   - `active_customers` — customers with ≥1 event that month
   - `revenue` — define "revenue" sensibly and document your definition
     in a comment or this README
   - `events_processed`

3. **`GET /customers/{id}/timeline`** → that customer's events, oldest first.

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
