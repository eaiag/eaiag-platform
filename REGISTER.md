# Requirements register

Each request is in the owner's words, with the check that proves it. "Built" means built on the branch named; nothing here is
public until the owner merges it and turns publishing on.

## V2 design, branch `feature/eaiag-v2-integration` (started 27 December 2026)

| Request | State | Proof |
|---|---|---|
| "You are using the wrong old colour choice, design, layout etc. I gave you new files made by Manus why didnt you use those?" (27 Dec) | Built | The first attempt simplified the design and was rejected. The pages now use Manus's own stylesheet and structure: `test_front_page_follows_the_manus_layout`, `test_exact_manus_colours_and_fonts`, and a side-by-side look at both pages |
| "Preserve the rotating hero stories" | Built | Browser test: changes every 7 seconds, arrows, numbers, pause, swipe; starts still for reduced motion |
| "colourful photography" | Waiting for picture sources | Built and shown to the owner with the five clean Manus pictures. Four of the nine carry "Unsplash+" watermarks; none has a source link. `eaiag/photos.py` refuses unlicensed pictures |
| "editorial layout" | Built | Checked at 1440, 390 and 320 pixels: nothing runs off the page |
| "audio briefings" | Built | The reader's device reads published stories: `test_audio_reads_only_the_published_words`. Recorded audio not started |
| "commercial intelligence features" | Partly built | Deal Window with filters, from published stories. Market prices need a source whose terms allow this use |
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
