# Bellhaven ↔ CRM sync

Keeps the CRM's picture of who owns each Bellhaven Senior Living facility matched to Bellhaven's own website. A daily run proposes changes. A person approves or rejects each one. Only approved changes reach the CRM.

```
website ──scrape──▶ 35 locations ─┐
                                  ├─ match + classify ──▶ proposals ──▶ review app ──approve──▶ CRM API
CRM API ──read────▶ accounts ─────┘                    └▶ skipped list (no decision needed, with reason)
```

## Run it

```bash
pip install -r requirements.txt
export CRM_API_TOKEN=bh_...            # your sandbox token
python -m pipeline.run --dry-run       # print proposals, change nothing
python -m pipeline.run                 # queue proposals in data/state.db (never writes to the CRM)
python -m app.review                   # review app at http://127.0.0.1:5050
python -m pytest -q                    # matching rules, billing rule, re-run safety
```

**Schedule:** `schedule/crontab` runs the pipeline daily at 3:17 AM on the machine that hosts the review app, so there is one copy of the decision history and nothing to sync.

## How matching works

**A facility's street address is its identity. Its name is not.** Every acquisition in this data renamed something. The matcher normalizes addresses (Rd/Road, NW/Northwest, Pk/Pike) and treats the same address in the same zip or city as a match. Without an address match it needs the same city plus a second signal: the same phone number, or a name at least 90% similar. That second rule is how Ashtabula matches, where the CRM holds a PO box.

The same rules rule out the look-alikes. The CRM's "Amberly Manor" is a Juniper Point facility in Colorado Springs, and "Union Square Senior Living" is on a different street in New Albany. Each review card shows the closest accounts and why they were ruled out.

**The scraper reads more than the directory.** The homepage says Bellhaven runs 35 communities, and the directory lists 34. The 35th, Bellhaven Meadows of Findlay, is linked only from a homepage announcement.

## What each finding becomes

| Finding | Outcome | In this data |
|---|---|---|
| Listed, right parent, outdated name, address or care type | Update the field | Sunny Acres → Bellhaven Willow Creek; Portsmouth zip 45626 → 45662 |
| Listed, wrong parent, nothing billed or nothing owed | Move the account to Bellhaven | Lima, Findlay, Zanesville, Kettering |
| Listed, wrong parent, has billed **and** still owes | Change of ownership: old account untouched, new account under Bellhaven, old one linked to it with `chow_current_account` | Marietta ($3,800 owed), Tiffin ($12,400 owed) |
| Listed, no CRM account | Create under Bellhaven | Amberly Manor, Union Square, Batavia, Carlisle |
| Several accounts for one facility | Keep one; mark the others Inactive with `duplicate_of_account`; move their contacts | Monroe ×3, Kettering ×3, Port Clinton, Erie, Owosso |
| Under Bellhaven, not listed, another company has the address | Sold. Still owes: keep it and link it to the new owner's existing account. Otherwise: duplicate of that account | Sandusky → Millstone Care of Sandusky ($5,200 owed) |
| Under Bellhaven, not listed, new owner unknown | Needs Review, with a note; Bellhaven link removed | Alliance, Coldwater |

When several accounts describe one facility, the one that stays is chosen in this order: already under Bellhaven, has billing history, has contacts, phone matches the website, belongs to a company Bellhaven says it acquired (the About page names Harborview and Cedar Trail), most similar name.

## Judgment calls

- **Sandusky follows the billing rule's intent.** The rule says to create an account under the new owner. Millstone already has one at that address, so creating another would manufacture a duplicate. The old account is preserved and linked to the existing one.
- **Facilities no longer listed lose the Bellhaven link.** A wrong parent is worse than none: reps would send contracts to Bellhaven's corporate office for a facility Bellhaven doesn't run. The note records the former parent. Neither account has billing history, so the billing rule allows the change.
- **The old account in a change of ownership gets no note.** "Leave it exactly as it is" means only the link changes. The explanation goes on the new account.
- **The website can't confirm a phone number or a billing address by itself.** The brief scopes name, address and care offerings, and phone isn't on that list. A website usually shows a main line and the building's street address; the CRM may hold a direct line or a billing PO box. So phone numbers change only with a second source (none in this data, so none changed; 16 are listed as "Phone to verify"), and a PO box replacement is shown as the reviewer's call, not a recommendation.
- **What I got wrong first.** My first version overwrote 14 phone numbers from the website and replaced Ashtabula's PO box. I caught both in review. The phones were restored by a one-off script, logged in the decision log as corrections. That is the only time a write bypassed the app, so I then added Undo to the app and used it for Ashtabula.

## Safety and re-runs

- The daily run never writes to the CRM. Approve is the only path that does. Undo restores an approved field change and reopens the decision.
- Each proposal has a key built from the exact change. Approved and rejected keys never come back. If the situation changes, the new change has a new key and is a new decision. Waiting items the CRM no longer needs are retired.
- Approve re-checks the live CRM against what the reviewer saw and refuses to write if anything changed. A retried create reuses the account the first attempt made.
- The website states its own community count. If a run finds fewer, it holds back every "no longer listed" proposal and the scheduled job fails loudly. A broken scrape should never unlink real accounts.

## The review app

Each card shows what's wrong, the fix, the evidence and rule behind it, what rejecting would cost, and exactly what Approve will write. The website and the CRM sit side by side with only the wrong values highlighted. Red is wrong, green is correct, amber is money, and yellow marks the recommended action. Views: the queue by priority, one decision at a time (A, R, S keys), the corrected CRM by state, the decision log, and the skipped list.

## How I used AI

I directed Claude through the build and checked its work against the raw data, account by account. My part was the judgment: what proves two records are the same facility, how the billing rule applies when the new owner already has an account, when one source isn't enough, and what deserves a reviewer's time. The pipeline makes no LLM calls. Every rule is deterministic and covered by a test.

## What I'd build next

- **More than one source of ownership.** Watch the acquirers' sites and state change-of-ownership filings, so a sale shows up from both sides.
- **A second source for phone numbers,** such as CMS provider data, so "Phone to verify" clears itself.
- **Route Needs Review to a person:** a task with a due date for the territory rep.
- **An earned auto-approve lane** for low-risk fixes with a near-100% approval record. Ownership and billing changes always stay with a person.
