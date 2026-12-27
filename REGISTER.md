# Requirements register

Each request is in the owner's words, with the check that proves it. "Built" means built on the branch named; nothing here is
public until the owner merges it and turns publishing on.

## V2 design, branch `feature/eaiag-v2-integration` (started 27 December 2026)

| Request | State | Proof |
|---|---|---|
| "Preserve the rotating hero stories" | Built | Browser test: the lead changes every 9 seconds, stops on a chosen number, holds under the pointer, stays still with reduced motion. `test_front_page_has_four_leads_then_the_rest_once_each` |
| Approved colours, fonts and headline sizes | Built, one adjustment | `test_approved_colours_and_readable_text`. Small red text and buttons use `#c90d1c`, because `#f51022` on white is hard to read at small sizes |
| "colourful photography" | Not started: needs licensed pictures | The register and checks are built (`eaiag/photos.py`). The Manus pictures have no source links and at least two are unpaid "Unsplash+" previews |
| "editorial layout" | Built | Screens checked at 1440, 390 and 320 pixels: nothing runs off the page |
| "audio briefings" | Not started | Needs approved recordings. The Manus version reads sample scripts aloud |
| "commercial intelligence features" | Partly built | Open opportunities table, from approved stories with a deadline still ahead. Market prices need a source whose terms allow this use |
| Summary, "Reported fact", "Official claim" and "Our analysis" stay | Built | `test_story_page_keeps_four_parts_and_has_its_own_address` |
| "keeps all 17 additions inactive pending approval" | Built | `test_new_sources_are_registered_but_off` |
| World Bank project links | Built | `test_worldbank_projects_and_notices_link_to_their_own_pages` |
| "Replacing the temporary logo" | Waiting for the owner's logo file | The masthead uses the plain name EAIAG |
| "functional advertising submissions and campaign management" | Not started | After launch. The labelled sponsor place works: `test_sponsor_is_labelled_on_the_front_page` |
| "Connecting actual MP4 videos" | Not started | After launch |

## Known faults, not part of this branch

- The daily Shorts job fails because Pillow is not installed in the scheduled run.
- Drafts written before 27 December may tell readers the source was cut off; the check covers new drafts only.
- An old story that says something is "due" on a future date can still be shortlisted. Approval refuses it.
