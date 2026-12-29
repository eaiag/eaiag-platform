# The news desk: how ChatGPT delivers the news

ChatGPT finds, writes and orders the news (owner, 29 December 2026). The owner approves. Claude looks after the platform and checks stories against their sources when asked.

## What to do

1. Work on the branch called `news`. Never on `main`, `data`, `review` or `site`.
2. Add one file for the day: `news/YYYY-MM-DD.yaml`. To correct it, change the same file.
3. Push. GitHub loads it as drafts in a few minutes and writes the result in `news/REPORT.md` on the same branch.
4. Fix anything the report refuses, and push again.
5. Tell the owner the edition is ready to read.

**Never** run the "approve drafts" or "pipeline" workflows, change a GitHub setting, or edit code. Approval belongs to the owner alone. Changing a story after approval sends it back for approval.

This repository is public, so anyone can read a file here before it is approved. Put nothing confidential in it.

## The file

The order in the file is the order on the front page. The first four stories lead. See `docs/examples/edition.yaml`.

| Field | What goes in it |
|---|---|
| `headline` | 8 to 14 words. Up to 160 characters |
| `summary` | What happened, in 25 to 45 words |
| `facts` | Further facts and figures that add to the summary, not a repeat of it |
| `who_says_what` | Claims and forecasts, each with the name of who made it. May be empty |
| `analysis` | What it means for African business. Shown on the front page as "For Africa" |
| `notes` | Every fact and figure you used, as you read it in the source, in your own short notes. Not shown to readers. Any figure in the story that is missing here blocks approval |
| `sectors` | One or more keys, main one first: business, invest, transport, realestate, farming, land, carbon, tech, minerals, oil, energy, tourism, arts, environment, manufacturing, health, education, sports, culture |
| `countries` | African countries the story is about, or `[]` for a world story |
| `source` | `publisher`, `title`, `url` (https) and `published` (the date on the source) |
| `more_sources` | Optional, same fields |
| `stage` | Only for projects: `announced`, `financing`, `tender_open` or `closed`. This puts the story in the Deal Window |
| `deadline`, `deadline_note` | Only for tenders and calls. Give the time zone in the note |

Put text that contains a colon inside double quotes.

## The rules that do not change

- Sources at most seven days old, except a tender or call whose deadline is still open. Watch for old announcements reprinted as new: on 29 December a "new" Japan pledge turned out to be from May 2008.
- Open and read the source. Use the original announcement where there is one. No figure, date or quote from memory.
- EAIAG's own words. Quote only a short passage, with the name of who said it. Respect paywalls and site terms.
- Do not call a story "verified". Do not tell readers a text was cut off.
- No live market prices until there is a permitted data source.
- Land, carbon, allegations and investment promotions need the owner's sign-off. The report says when.
- No more than two stories from one publisher in an edition.
- Clients and advertisers get no favourable coverage. Say so in the story if one is involved.
- Pictures are chosen by the website from the licensed library. Ask Claude to add one.

Aim for 12 to 16 good stories. Every approved story goes out the next morning, up to twenty. A shorter edition of strong stories beats a longer weak one.
