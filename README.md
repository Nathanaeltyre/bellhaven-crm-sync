# Bellhaven ↔ CRM sync

Keeps Bellhaven Senior Living's facility list in the CRM matched to what Bellhaven publishes on its website: right parent, no duplicates, nothing stale, billing history protected. A daily pipeline proposes changes. A person approves them. Only approved changes reach the CRM.

```
website ──scrape──▶ 35 locations ─┐
                                  ├─ match + classify ──▶ proposals (P1–P4) ──▶ review app ──approve──▶ CRM API
CRM API ──read────▶ 121 accounts ─┘                     └▶ skipped list (no decision needed, with reason)
```

## Run it

```bash
pip install -r requirements.txt
export CRM_API_TOKEN=bh_...            # your sandbox token
python -m pipeline.run --dry-run       # print proposals, touch nothing
python -m pipeline.run                 # queue proposals in data/state.db (never writes to the CRM)
python -m app.review                   # http://127.0.0.1:5050
python -m pytest -q                    # matching rules, billing SOP, idempotency
```

Schedule: `.github/workflows/daily-sync.yml` (switch on with repo variable `SYNC_ENABLED=true` + secret `CRM_API_TOKEN`) runs at 3:17 AM PT, runs the tests, queues proposals, and commits `data/state.db` back so decisions carry from run to run. Plain cron equivalent:

```cron
17 3 * * *  cd /opt/bellhaven-sync && CRM_API_TOKEN=... python -m pipeline.run >> logs/sync.log 2>&1
```

## How matching works

**Street address is the identity of a facility. Names are not.** Every acquisition in this data renames something (Riverbend Manor → Bellhaven of Chagrin Falls, Cedar Trail of Zanesville → Bellhaven of Zanesville). So the matcher normalizes addresses (Rd/Road, NW/Northwest, Pk/Pike) and treats an address match in the same zip or city as a match. Without an address match, it needs the same city **plus** an independent signal: an exact phone, or a name ≥90% similar. That second rule catches Ashtabula, where the CRM holds a PO box but the phone and name match.

The same rules ruled out the decoys. The CRM's "Amberly Manor" is a Juniper Point facility in Colorado Springs, and "Union Square Senior Living" is a Juniper Point facility on a different New Albany street. Both are near misses, shown on the review card with the reason each was ruled out.

**Discovery goes past the directory.** The homepage says Bellhaven runs 35 communities, but the paginated directory lists 34. The 35th, Bellhaven Meadows of Findlay, is linked only from a homepage announcement. The scraper collects every `/communities/<slug>` link from the directory, the homepage and the About page.

**When several accounts describe one facility,** one survives and the rest become `duplicate_of_account` + Inactive, with their contacts moved to the survivor. The survivor is chosen by ranking, in this order: already under Bellhaven › has billing history › has contacts › phone matches › under a parent Bellhaven says it acquired (read off the About page: Harborview 2025, Cedar Trail 2026) › name similarity › lowest id.

### What each finding becomes

| Finding | Outcome | Examples |
|---|---|---|
| On site, right parent, stale fields | Update name / address / care type | Sunny Acres → Bellhaven Willow Creek; Portsmouth zip 45626 → 45662; Ashtabula PO box → street |
| Phone differs from the website | Changed only with a second source (blank CRM phone, or a contact on the account has the website's number); otherwise listed under *Phone to verify* | 15 differences, none confirmed, so none changed |
| On site, wrong parent, **no** revenue+AR lock | Re-parent in place (+ any field updates) | Lima (Harborview, $47K rev, $0 AR), Findlay (no parent), Zanesville, Kettering |
| On site, wrong parent, revenue **and** AR > 0 | **CHOW**: old account untouched except `chow_current_account`; new account under Bellhaven | Marietta ($3,800 AR), Tiffin ($12,400 AR) |
| On site, no CRM account | Create under Bellhaven | Amberly Manor, Union Square, Batavia, Carlisle |
| Extra accounts for the same facility | Duplicate → Inactive, pointer to survivor, contacts moved | Monroe ×3, Kettering ×3, Port Clinton, Erie, Owosso |
| Under Bellhaven, gone from site, **another owner has the address** | Sold. With revenue+AR: CHOW pointer to the existing owner account (no new account; one already exists). Without: duplicate of it | Sandusky → Millstone Care of Sandusky ($5,200 AR) |
| Under Bellhaven, gone from the site, new owner unknown | Needs Review + note; Bellhaven parent removed unless AR is open | Alliance, Coldwater |

Judgment calls worth defending in the walkthrough:
- **Sandusky** follows the SOP's intent rather than its literal steps. The SOP says to create the account under the correct parent, but Millstone already has one at that address, so creating another would manufacture a duplicate. The old account is preserved and points at the existing one.
- **Facilities no longer listed lose the Bellhaven link,** because a wrong parent is worse than no parent: reps would send contracts to Bellhaven's corporate office for a facility Bellhaven doesn't run. A note records who the former parent was.
- **The CHOW old account gets no note.** "Leave it exactly as it is" means only `chow_current_account` changes. The audit note goes on the new account instead.
- **Phone numbers need two sources.** A facility's website usually lists a main or marketing line; a rep may have saved a direct line. The website alone can't say which is right, so a phone changes only when the CRM has none or one of the account's own contacts has the website's number. My first version did overwrite phones from the website. I caught it in review, changed the rule, put the 14 original numbers back, and logged each one as a correction in the decision log.
- **Formatting-only differences are skipped, not proposed.** "1125 Logan Boulevard" and "Logan Blvd" are the same address, and rewriting one into the other wastes a reviewer's time. Every skip is listed in the app with its reason.

## How it's run

1. **Most important first.** The summary at the top shows seven numbers, in order of importance. *Correct owner* (how many listed facilities are linked to Bellhaven) is the largest. Next is *Billing at risk*: unpaid balances on accounts changing owner, which becomes *Billing protected* once they're handled. The review queue uses the same order: Priority 1 is a wrong or missing owner, 2 is duplicates and facilities no longer listed, 3 is outdated names and addresses, 4 is outdated phone numbers.
2. **Check the website before trusting what's missing from it.** The site states how many communities Bellhaven runs. If a run finds fewer (the site changed, a page failed), it still proposes what it found, but holds back every "no longer listed" change and fails the scheduled job so someone looks. A broken scrape should never wipe out real accounts overnight.
3. **Every difference gets a clear outcome.** It's either proposed with its evidence, skipped with a one-line reason anyone can check, or, when the owner is genuinely unknown, marked Needs Review in the CRM for a person to follow up.
4. **The recommendation is obvious.** Each card opens with *What's wrong* (in red), then *The fix* (in green), then *Why this fix*: a checklist of the evidence and the rule it follows. Last is *If you reject*: what it costs. The website and CRM sit side by side, and only the wrong values light up. Approving the recommendation is the one prominent button.
5. **One decision at a time.** The "One at a time" view shows the most important open decision with a progress bar. Keys: A to approve, R to reject, S to skip.
6. **Colors mean one thing each.** Red is wrong, green is correct, amber is money, and yellow (Clipboard's brand color) marks the recommended action. Nothing wrong is ever shown in green.
7. **Every change leaves a trail.** CRM notes are tagged (`[bellhaven-sync 2026-12-07] #reparent …`) so they're searchable, and every approve and reject is logged with a number (D001, D002…), exportable as markdown.

## Safety and re-runs

- `pipeline.run` never writes to the CRM. The Approve button in `app/review.py` is the only write path.
- Proposals are keyed by kind + target + a hash of the exact change. Approved and rejected keys never come back. A changed situation gets a new key, so it's re-proposed as a new decision. Pending items the CRM no longer supports (someone fixed them by hand) are marked *superseded*.
- Apply checks each proposal's "before" values against the live CRM and refuses to write if anything changed after review. Creates are idempotent: a retried create reuses the account the first attempt made.
- Accounts already resolved (`duplicate_of_account` or `chow_current_account` set) are history, not match candidates. That's why re-runs after approval converge to zero new proposals.

## How I used AI

I directed Claude (Opus) through the build: exploring the site and API, writing the scraper, matcher, review app and tests, and stress-testing the edge cases. My job was the judgment: what proves two records are the same facility, how the billing rule applies when the new owner already has an account, what a facility no longer listed should lose, and what deserves a reviewer's time versus the skipped list. I checked the output against the raw data account by account, not by trusting the summary. The pipeline itself makes no LLM calls. Every decision rule is deterministic and covered by a test.

## What I'd build next

- **Ownership feeds, not just one website.** Run the same matcher against the acquirers' sites (Millstone, Juniper Point, Stonebridge) and state licensing CHOW filings, so sales are detected from both sides instead of inferred from an absence.
- **Route Needs Review to a person.** Open a task with a due date for each facility no longer listed, assigned to the territory rep, instead of leaving it as a CRM status.
- **Auto-approve lane, earned.** After a few weeks of review data, let phone-only P4 updates on address-matched accounts skip the queue when their historical approval rate is ~100%. Everything touching parents or billing stays human.
- **Weekly scenario run.** A fixture-driven sandbox run (renames, splits, a broken scrape, a sale with open AR) before any matcher change ships.

---
Time spent: _(fill in)_
