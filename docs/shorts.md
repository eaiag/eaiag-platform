# EAIAG Briefs (the videos)

Readers see one name on every video and post: **EAIAG Briefs** (owner, 29 Dec 2026). The segment names below only label the daily slots; the code and commands still say "shorts".

Seven short videos a day, every day, cut from briefs that editors have already approved and published. Everything runs on EAIAG's own server with free tools: Pillow draws the frames and ffmpeg encodes them. No paid video service, no stock footage, no AI credits.

## The daily slots (East Africa Time)

| Time | Segment | Format | What it shows |
|---|---|---|---|
| 07:30 | EAIAG in 60 | 60 s | The top three briefs |
| 10:00 | The Deal Window | 90 s | An opportunity with its stage and closing date |
| 12:30 | Flash | 15 s | The top story |
| 15:00 | Sector Spotlight | 30 s | A sector, rotating daily so all 19 get airtime |
| 17:30 | Global Markets | 30 s | A world market story that moves African business |
| 19:00 | Closing Soon | 15 s | The next deadline |
| 21:00 | The Day in 60 | 60 s | Recap of the day's stories |

A slot with no suitable published brief is skipped, never padded.

## What each short contains

Each short is written to `shorts/<date>-<time>/`:

- `video-9x16.mp4` (TikTok, Reels, YouTube Shorts, WhatsApp Status), `video-1x1.mp4` (LinkedIn, Facebook) and `video-16x9.mp4` (YouTube, the website)
- `captions.srt`, burned-in text already matches it
- `carousel-1.png` to `carousel-8.png` for Instagram and LinkedIn
- `post-<channel>.txt` for YouTube, TikTok, Instagram, Facebook, LinkedIn, X and WhatsApp: EAIAG's summary in up to 100 words, a tracked link to the full story on eaiag.com (`utm_source=<channel>`), the Reported label and hashtags. Posts don't name or link sources: readers find them on the brief page. The X version fits 280 characters.
- `voiceover-script.txt` for anyone who records a voice track
- `manifest.json`

On screen: a picture above and the words below. The picture is a registered library photo that matches the story's main sector (`eaiag/photos.yaml`), with its credit; when there is none, it is the moving dotted map of Africa with the story's countries marked. The words are the headline, up to three sentences of the summary, the closing date for an opportunity, and an end card with a QR code and @eaiag1. A sentence with exactly one amount shows it large, copied exactly; with two or more, none is picked out. The Reported label and the source are always visible. Colours and fonts are the website's. The bottom of a 9:16 video is left empty because TikTok, Reels and Shorts cover it with their own buttons. Every word comes from the published brief, so the editor's approval covers it.

## The voice

A free computer voice reads the headline and the sentences on screen, and nothing else. It is Kokoro (Apache 2.0 licence): it runs on our own machine, so there is no fee, no account and no text sent anywhere. Set `EAIAG_SHORTS_VOICE` to `bf_emma` (British woman) or `bm_george` (British man), or to both with a comma so that they take turns through the day (the owner likes both, 27 Dec 2026), install `pip install -e ".[voice]"` and run `eaiag shorts voice` once to download it (about 200 MB, checked against a fingerprint). With a voice, each scene lasts as long as its words take to say, so the lengths in the table are a guide. The video and its captions carry no wording about the voice (owner, 29 Dec 2026). The AI switch that Instagram, TikTok and other platforms require is set at posting time and is not part of the video. If a voice is set and cannot be used, rendering stops instead of making silent videos.

## Review and posting

1. `eaiag shorts render` (cron, 05:00 EAT) renders the day and records each short as `rendered`.
2. An editor watches each one in the newsroom at `/shorts` and approves or rejects it.
3. Posting is **off** by default. When the owner sets `EAIAG_SHORTS_POSTING=on`, `eaiag shorts outbox` copies approved shorts into `shorts/outbox/<channel>/`, ready to upload with each channel's own free tools. Nothing posts by itself. Automatic upload through each platform's official API can be added later, once the owner opens the accounts.

## Setup

Install the free extras: `pip install -e ".[shorts]"` and ffmpeg (https://ffmpeg.org/download.html; on Windows `winget install ffmpeg`). Rendering one 90-second short in three sizes takes under a minute on a small server; the full day takes a few minutes.

The fonts are Source Serif 4 and Inter (SIL Open Font License, see `eaiag/shorts/fonts/OFL.txt`).
