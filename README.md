# maildesk

A four-agent system that reads a job-search mailbox, sorts every email into one
of four classes, writes the replies that deserve one, and leaves a task for
everything else. It never sends anything.

**Live report:** https://civilawey.github.io/maildesk/

Built as a portfolio piece for an AI Architect programme: a working
multi-agent pipeline where each of the seven components around the model is a
real, separate thing in the code.

## What it does

```
inbox.json  ->  Reader  ->  Classifier  ->  Writer  ->  Reviewer  ->  _site/
                clean       one class      reply or     hard rules
                + context   + evidence     task
```

- **Reader** normalises each email, drops what the owner sent himself, and
  attaches what the memory layer already knows about that company.
- **Classifier** gives each email exactly one class (`opportunity`,
  `rejection`, `follow_up`, `spam`) plus the phrase that decided it and a
  confidence score. Low confidence becomes `needs_review` instead of a guess.
- **Writer** decides whether the email needs a reply, a task, or nothing, and
  writes the draft when a reply is the right move.
- **Reviewer** checks every draft against hard rules: no `Engineer` in a job
  title, no salary figure, no unfilled placeholder, signature present.

## The seven components

| component | where |
|---|---|
| Personality | `PERSONA` (voice rules: calm, direct, no adjectives) |
| Instructions | the four agents + the class-to-action rules in `RuleBrain` |
| Context | `ReaderAgent` (sender, company, prior contact, language) |
| Memory | `Memory` (profile, company history, what previous runs learned) |
| Knowledge base | `KNOWLEDGE` (title, 22 years, sectors, salary policy, company history) |
| Permissions | `POLICY` — `mail.send` and `external.publish` are declared and **denied** |
| Tools & APIs | `TOOLS` — `inbox.read`, `draft.write`, `memory.write`, and a `mail.send` that always raises |

The guardrail is the point: the writer has no send tool at all. The run ends by
attempting `mail.send` on every draft, and the policy blocks 3 of 3.

## Run it

```
python maildesk.py --out _site
```

Standard library only. No keys, no network, no installs. It writes
`_site/index.html` plus one page per step, `_site/trace.jsonl` (every decision,
one JSON line) and `_site/summary.json`.

### Optional: a model behind the same interface

`RuleBrain` is deterministic keyword scoring. `LLMBrain` implements the same
four methods (`classify`, `extract`, `decide`, `compose`) against a model:

```
# local, free, offline after the first download (Ollama)
MAILDESK_BRAIN=llm MAILDESK_PROVIDER=ollama MAILDESK_MODEL=qwen2.5:7b \
MAILDESK_BASE_URL=http://127.0.0.1:11434/v1 python maildesk.py

# or a hosted model
MAILDESK_BRAIN=llm MAILDESK_PROVIDER=anthropic MAILDESK_API_KEY=... python maildesk.py
```

If the model is down or returns something unparseable, the run falls back to
the rules for that email and logs `fallback N`. The pipeline finishes either way.

## The data

`inbox.json` is 133 real job-search emails from the author's own mailbox,
**anonymised before publication**:

- every sender is `person-NN@example.com`, `notifications@example.com` or
  `mailer-daemon@example.com` (the category is kept, the identity is not)
- company names are replaced with `Company NN`, consistently across emails and
  the knowledge base
- email addresses, phone numbers, domains and links inside bodies are replaced
  with `[email]`, `[phone]`, `[domain]`, `[link]`
- bodies are truncated to 600 characters
- nothing in the file identifies a person or a real employer

Classification quality is therefore slightly lower than on the raw mailbox
(shortened bodies lose some signals), which is why a handful of emails land in
`needs_review`. That is the honest version.

## Output

- `_site/index.html` — dashboard: counts, architecture, permission table, memory
- `_site/steps/` — one page per step (run log, reader, classifier, writer)
- `_site/drafts/` — the replies, as files, waiting for a human
- `_site/trace.jsonl` — the audit trail

## Licence

MIT for the code. The data is a redacted demo set.
