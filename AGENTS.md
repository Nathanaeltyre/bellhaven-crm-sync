# Working in this repo

This is a take-home assessment that is graded on two things: the code, and the final state of a CRM sandbox that the code writes to. Changes here are usually made live, during a walkthrough, while an interviewer watches. Be fast, keep changes small, and never touch the CRM yourself.

## What the system does

A daily run scrapes Bellhaven Senior Living's website, matches its facilities to CRM accounts, and queues proposed fixes. A person approves or rejects each one in a local Flask app. Approve is the only thing that writes to the CRM. README.md explains every rule and judgment call; read it before changing behavior.

## Map

| File | What lives there |
|---|---|
| `pipeline/scraper.py` | Reads the website. Add or change scraped fields here. |
| `pipeline/normalize.py` | Address, phone and name normalization; website-to-CRM care type mapping. |
| `pipeline/matcher.py` | All decision rules: what counts as a match, the billing rule (`billing_lock`), duplicates, sold and no-longer-listed facilities, the phone rule, priorities. Most rule changes go here. |
| `pipeline/apply.py` | Executes an approved proposal against the CRM. |
| `pipeline/store.py` | SQLite state (`data/state.db`): proposals, decisions, runs, skipped findings. |
| `pipeline/signals.py` | The summary numbers and the corrected-CRM view. |
| `pipeline/run.py` | Entry point for the daily run. |
| `app/review.py` | Routes for the review app. |
| `app/present.py` | Turns a proposal into what the reviewer reads: what's wrong, the fix, why, steps. |
| `app/templates.py` | All HTML and CSS. |
| `tests/test_matcher.py` | Rule tests against a saved snapshot in `tests/fixtures/`. They run offline. |
| `schedule/crontab` | The daily schedule. |

## Hard limits

- Never approve, reject or undo a proposal, and never call the app's `/decide`, `/undo` or `/run` routes. Those are the owner's clicks.
- Never send a POST or PATCH to the CRM API. Reading (GET) is fine.
- Never run `python -m pipeline.run` without `--dry-run`. Never edit or delete `data/state.db`.
- Never commit `data/` or push straight to `main`. A pull request is the way in.
- Don't rename proposal kinds or change how proposal keys are built (`Proposal.finalize`). Keys are what keep decided items from coming back.

## How to make a change

1. Say in one sentence what you will change and in which file, then do it. Smallest change that works.
2. If a rule changed, add or update a test in `tests/test_matcher.py`.
3. Run `python -m pytest -q` (install `requirements.txt` first if needed). All tests must pass. They run offline.
4. If you can reach the internet and `CRM_API_TOKEN` is set, run `python -m pipeline.run --dry-run` and report what it now proposes. In a cloud workspace the website is usually blocked: skip this step and say so. Don't treat it as a failure.
5. Hand it back:
   - **Cloud workspace (ChatGPT Codex app):** commit to a new branch and open a pull request against `main`. Leave `data/` out of the commit. The owner merges it and pulls to their Mac.
   - **On the owner's machine:** leave the files changed and uncommitted.
6. End with three lines: what changed, the test result, and what the owner will see in the app after restarting it and clicking Run pipeline.

## Local review app on the owner's Mac

- The checkout is `~/bellhaven-crm-sync`. To update it, run `cd ~/bellhaven-crm-sync && git switch main && git pull --ff-only origin main`.
- Use the checkout's `.venv` to run the app. If Flask is missing, run `cd ~/bellhaven-crm-sync && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt`.
- Stop the previous app with Control+C in its Terminal window. With `CRM_API_TOKEN` set for the app process, run `cd ~/bellhaven-crm-sync && .venv/bin/python -m app.review` and refresh `http://127.0.0.1:5050`.
- If the page shows an internal server error, check the Terminal traceback. `RuntimeError: Set CRM_API_TOKEN` means Flask started but the process is missing the sandbox token. Set the token locally before restarting. On macOS zsh, `read -rs 'CRM_API_TOKEN?CRM API token: ' && export CRM_API_TOKEN` accepts it without displaying it.
- Give the owner a complete, pasteable Terminal command from `~/bellhaven-crm-sync`. Keep credential values out of project files.

## Conventions

- Text a reviewer reads is plain language: "still unpaid", not "AR"; "change of ownership", not "CHOW". No jargon, no brand terms.
- Colors each mean one thing: red is wrong, green is correct, amber is money, yellow is the recommended action. Never show something wrong in green.
- Layouts stay dense: no large empty areas, and no line that wraps a single word.
- The pipeline makes no LLM calls. Every rule is deterministic.
