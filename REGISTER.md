# Requirements register

Each request is in the owner's words, with the check that proves it. "Built" means built on the branch named; nothing here is
public until the owner merges it and turns publishing on.

## V2 design, branch `feature/eaiag-v2-integration` (started 27 December 2026)

| Request | State | Proof |
|---|---|---|
| "You are using the wrong old colour choice, design, layout etc. I gave you new files made by Manus why didnt you use those?" (27 Dec) | Built | The first attempt simplified the design and was rejected. The pages now use Manus's own stylesheet and structure: `test_front_page_follows_the_manus_layout`, `test_exact_manus_colours_and_fonts`, and a side-by-side look at both pages |
| "Preserve the rotating hero stories" | Built | Browser test: changes every 7 seconds, arrows, numbers, pause, swipe; starts still for reduced motion |
| "colourful photography" | Partly built | Two of the nine Manus pictures are traced to free Unsplash pages and in use. Four are watermarked "Unsplash+" previews (paid licence). Three have no source page. `eaiag/photos.py` refuses unlicensed pictures |
| "editorial layout" | Built | Checked at 1440, 390 and 320 pixels: nothing runs off the page |
| "audio briefings" | Built | The reader's device reads published stories: `test_audio_reads_only_the_published_words`. Recorded audio not started |
| "commercial intelligence features" | Partly built | Deal Window with filters, from published stories. Market prices need a source whose terms allow this use |
| Summary, "Reported fact", "Official claim" and "Our analysis" stay | Built | `test_story_page_keeps_four_parts_and_has_its_own_address` |
| "keeps all 17 additions inactive pending approval" | Built | `test_new_sources_are_registered_but_off` |
| World Bank project links | Built | `test_worldbank_projects_and_notices_link_to_their_own_pages` |
| "Replacing the temporary logo" | Waiting for the owner's logo file | The masthead uses the plain name EAIAG |
| "functional advertising submissions and campaign management" | Not started | After launch. The labelled sponsor place works: `test_sponsor_is_labelled_on_the_front_page` |
| "Connecting actual MP4 videos" | Not started | After launch |

## Branch `claude/everything-works-photos` (27 December 2026)

| Request | State | Proof |
|---|---|---|
| "keep Manus badge off" | Built | `test_no_manus_badge_script_or_name_on_any_page` |
| "making sure everything else works" | Built | Shorts job installs Pillow: `test_shorts_job_installs_what_it_needs`. Old drafts are checked for cut-off wording at preview and approval: `test_old_draft_with_cut_off_wording_cannot_be_approved`. "Due to open" is no longer a deadline: `test_due_is_a_deadline_only_for_something_handed_in`. The scheduled jobs themselves are proven only when they next run |
| "no need for you to ask for permission to use and copyright stuff" | Followed | Pictures are traced or left out without asking the owner. A licence is never guessed |

## Shorts look, branch `claude/shorts-new-look` (27 December 2026)

| Request | State | Proof |
|---|---|---|
| New Shorts look: website colours, ChatGPT layout ("go ahead but let see them first") | Built, waiting for the owner to see the samples | `test_the_new_look_uses_the_website_colours`, `test_large_figure_is_copied_and_never_chosen_between_two`, `test_source_line_and_photo_credit`. Not merged |
| Sentences no longer break after "Dr." or "p.m." | Built | `test_abbreviations_do_not_break_sentences` |
| "the have no audio" (27 Dec) | Built, waiting for the word to merge. "both voices of male and female sound good": the two take turns, `test_the_two_voices_take_turns_through_the_day` | `test_the_voice_sets_the_pace_and_is_in_the_video`, `test_a_missing_voice_stops_the_render`. Samples checked by speech recognition, not by ear |

## The app, branch `claude/installable-app` (27 December 2026)

| Request | State | Proof |
|---|---|---|
| "and app" (install EAIAG on a phone) | Built, waiting for the owner to see it | `tests/test_app.py` and a browser test: installable, reads offline, forgets removed stories. Not tried on a real phone yet |
| "does the app attach to the website" | Yes, it is the website | `docs/app.md` |
| "most africans dont use scanners for QR codes", then "All three options be available" | Built | Install button, WhatsApp link, and the QR code last: `test_app_page_offers_all_three_ways` |
| Notifications, choosing interests, Discover | Not started | After launch |

## Working with ChatGPT, branch `claude/working-together` (27 December 2026)

| Request | State | Proof |
|---|---|---|
| Split of work between Claude and ChatGPT, and shared records so the owner is not the messenger | Written, waiting for the owner's word | `WORKING_TOGETHER.md`: one file in place of the eight proposed |

## Front-page pictures, branch `claude/front-page-pictures` (29 December 2026)

| Request | State | Proof |
|---|---|---|
| "Some imagery on the front page is not opening" | Built, waiting for the owner's word to merge | Cause: only two pictures were registered, so other leads showed an empty grey box. 18 Pexels pictures added with photographer and source page: `test_every_sector_has_a_picture`. A picture is matched to the headline too: `test_a_refinery_story_does_not_get_solar_panels`. A lead without a free picture shows its sector name: `test_a_lead_without_a_picture_shows_its_sector_and_never_an_empty_box` |

## 29 Dec 2026: launch edition revised after the ChatGPT editorial review

Owner: "I think ChatGpt should produce the news: See the review".

- Built: the editor's order of an edition (`briefs.position`); one picture per story and no picture shared by two stories of an edition; pictures of another country are never used; an own-made route map; Latest business news leaves out the lead stories; related stories put the same country first; "Official claim" now reads "Who says what".
- Proven by tests: `test_pictures_respect_the_country_and_keep_to_their_story`, `test_editor_order_leads_and_headlines_are_not_repeated_in_latest`.
- Not started: Outlook and other story formats, a sector breakdown for the Kenya projects, a Uganda story, 12 to 16 stories an edition.

## 29 Dec 2026: ChatGPT writes the news

Owner: "We should change the arrangement/roles. please give ChatGpt access to where the News is produced so it does that role".

- Built: the news desk (`eaiag/newsdesk.py`, `.github/workflows/news.yml`, `docs/news-desk.md`), the changed roles in `WORKING_TOGETHER.md`, and no overnight drafting timer.
- Proven by tests: `tests/test_newsdesk.py`. It creates drafts only, refuses bad stories with a reason, and changed wording loses its approval.
- Open until used: a first real delivery by ChatGPT. ChatGPT pushes with the owner's GitHub login, so GitHub cannot tell the two apart.

## 29 Dec 2026: the 40-story launch edition

- "Can you get imagery,layout and high quality polish up": built. 40 stories, 40 different credited pictures, each story once in the news sections.
- "All articles have different dates on them" / "They need a date we publish them": built. Lists show EAIAG's publishing day; the source's own date stays on the story page.
- "Also remove the $50 publishing fee": built. No price on the website.
- "Is there a reason we are only carrying 8 stories per publication?" and "Approved, publish all 40 together": built. An edition and a news desk file hold up to 40. This replaces PR 29.
- Not built: four editions a day (issue 30). The owner chose one launch edition.

## 29 Dec 2026, evening: after launch

- "The website does not have a 'share' option": built, waiting for the owner's merge. Share in the header of every page; Send, WhatsApp, Facebook, X, LinkedIn and Copy link at the top and bottom of every story. Pressed in a browser as Android, iPhone, Windows and inside Facebook.
- "Download does not work": built, waiting for the owner's merge. The install button was hidden unless the browser offered its own install window. It now always shows and opens that window or says exactly what to press.
- "We did not post on Social Media channels": not posted. Nothing was scheduled. Found on the way: the videos took the last stories in the edition; they now follow the editor's order.

## 30 Dec 2026: the second edition

- "I saw several stories from yesterday they need to come off": built, waiting for the owner's merge. An edition of 12 or more stories has the front page to itself; earlier stories keep their own pages, lists and links (the social videos point to them).
- Better pictures for the livestock, fish farming, rupee, India investment and gas engine stories: built, five Pexels pictures with their licence.
- Proven by test: `test_a_full_new_edition_has_the_front_page_to_itself`.
- "the first pane of the new page is too small when I scroll its a bit funny": built, waiting for the owner's merge. Cause: the first section changed height (658 to 730 pixels) with every lead story, so the page jumped. It now keeps the height of the tallest story. On large screens the page is wider (1640 pixels), the picture is larger and the summary shows. Measured in a browser at ten sizes from 390 to 2560 pixels: no change of height and no sideways scrolling; left alone for 15 seconds, the page below did not move.
- "Also we need share option on the desktop website version": built, waiting for the owner's merge. A Share button beside Search on every page: WhatsApp, Facebook, LinkedIn, X, Email, Copy link. Phones keep their own share window.
- Found after the merge of PR 35, on the live site: in a window about 1,025 pixels wide the header was cramped and Share touched Advertise. My ten-size test measured scrolling and height but not the header. Fixed in the next pull request and measured at eighteen widths: no wrapped menu, no touching buttons.
- Found after the merge of PR 36, on the live site: a browser that had opened eaiag.com before kept showing the saved, older styles. Fixed in the next pull request: the styles and the script carry the version of their content in their address. Proven in a browser: a visitor with the old copy gets the new design on the first page, and saved stories still open with their design without a connection.
- 30 Dec 2026, found while making the day's videos: the large red figure read "KSh2.1 billion" as "1 billion" and "Sh323.53 billion" as "53 billion", and one photo size stopped the video maker altogether. Both fixed; every sentence of every published story compared before and after, and every registered photo drawn in all three sizes.
- 30 Dec 2026: GitHub's timer never started the 07:00 edition or the 07:30 videos (its only morning run was the 06:00 collection, at 07:40). The owner's words at 14:13: "please publish it"; published by hand at 14:14, 31 stories. Backup built in this pull request: `morning.yml` looks every 15 minutes from 07:07 to 11:52 EAT and after each timed run, and starts what is missing. Checked against that morning's real database: at 07:40 it reports "publish". Limit: GitHub also decides when these checks start, so an exact 07:00 is not guaranteed. Open: prove it on a live morning.
- Owner, 30 Dec 2026: "we need find out how to track how many people have visited the website", then "Set up the visitor count". Partly built: the privacy page explains the count (this pull request). Still to do: Web Analytics is switched on in Cloudflare (Workers & Pages, the EAIAG project, Metrics, Enable), then checked on the live site. Cloudflare adds its script at the next deployment; nothing is added to our templates.
- Owner, 31 Dec 2026: "Fish farming story was there yesterday and or the image. The Kenya image has appeared three times". Ten of the 20 pictures in the preview had been used on 29 or 30 December. Built: a picture rests for seven days after an edition uses it, and a story with no fresh picture goes without; 19 new Pexels pictures. Checked against the live site: no picture in the edition of 31 December was used on 29 or 30 December, and every published story keeps its picture. Limit: the picture library needs new pictures for each edition.
- Owner, 1 Jan 2027: "go ahead" (new pictures for ChatGPT's 18 stories of 1 January, then a preview). Every suitable picture had been used in the past week. Built: 18 new Pexels pictures, each with its source page, photographer and licence. Checked in the preview: 18 stories, 18 different pictures, each on its own subject, none used by an earlier edition. Nothing is approved or published by this change.
- Owner, 2 Jan 2027: "please check the news ChatGpt has prepared for 02.01.2027 and get it ready for publication". Built: 22 new Pexels pictures, each with its source page, photographer and licence. Checked in the preview: 22 stories, 22 different pictures, each on its own subject, none used by an earlier edition, no story repeated. Nothing is approved or published by this change.
