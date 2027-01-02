import json
import shutil
import subprocess
from datetime import date, datetime, timezone

import pytest

pytest.importorskip("PIL")
pytest.importorskip("segno")

from eaiag.models import Brief, Short
from eaiag.shorts import service, voice
from eaiag.shorts import render
from eaiag.shorts.plan import ASPECTS, FORMATS, plan_day, sentences
from eaiag.shorts.render import Painter, figure_in, post_text, render_plan, scene_photos, source_line

NOW = datetime(2026, 12, 19, 6, tzinfo=timezone.utc)
DAY = date(2026, 12, 20)
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def _briefs(session, opportunity=True):
    session.add_all([
        Brief(headline="SAMPLE: Port authority invites bids for a container terminal",
              summary="SAMPLE CONTENT. The authority published an invitation for bids. Bidders must register first.",
              sectors=["transport"], countries=["Kenya"], region="East Africa", stage="tender_open" if opportunity else "",
              deadline=date(2027, 1, 30) if opportunity else None, sources=[{"publisher": "Sample Ports", "url": "https://example.org/n"}],
              status="published", approved_at=NOW),
        Brief(headline="SAMPLE: Central bank holds its policy rate", summary="SAMPLE CONTENT. The committee kept the rate unchanged.",
              sectors=["business"], region="Global Markets", sources=[{"publisher": "Sample Bank", "url": "https://example.org/r"}],
              status="published", approved_at=NOW),
        Brief(headline="SAMPLE: Draft waiting for review", summary="Not approved.", sectors=["energy"], status="pending"),
    ])
    session.flush()


def test_plan_uses_only_published_briefs_and_fills_each_format(session):
    _briefs(session)
    plans = plan_day(session, DAY)
    assert len(plans) == 7
    for p in plans:
        assert all(b.status == "published" for b in p.briefs)
        assert abs(sum(s.seconds for s in p.scenes) - FORMATS[p.slot.fmt]) < 0.05
        text = " ".join(f"{b.headline} {b.summary}" for b in p.briefs)
        for s in p.scenes:
            if s.kind in ("title", "point"):
                assert s.text.rstrip("…").split()[-1] in text  # on-screen words come from the brief
    deal = next(p for p in plans if p.slot.segment == "The Deal Window")
    assert any(s.kind == "deadline" and "30 January 2027" in s.text for s in deal.scenes)
    assert next(p for p in plans if p.slot.segment == "Global Markets").briefs[0].region == "Global Markets"


def test_slots_without_a_suitable_brief_are_left_out(session):
    _briefs(session, opportunity=False)
    segments = [p.slot.segment for p in plan_day(session, DAY)]
    assert "The Deal Window" not in segments and "Closing Soon" not in segments


def test_captions_carry_links_label_and_fit_x(session):
    _briefs(session)
    plan = plan_day(session, DAY)[0]
    li = post_text(plan, "linkedin", "https://eaiag.com")
    assert "utm_source=linkedin" in li and "Reported" in li and "eaiag.com" in li
    assert "example.org" not in li and "source" not in li.replace("utm_source", "").lower()
    assert "https://eaiag.com/newsletter" in li and plan.scenes[-1].sub.endswith("eaiag.com/newsletter")
    assert len(li.split("\n\n")[0].split()) <= 103  # at most 100 words of EAIAG summary, never padded
    assert len(post_text(plan, "x", "https://eaiag.com")) <= 280


@needs_ffmpeg
def test_render_review_and_outbox(session, tmp_path):
    _briefs(session)
    plan = next(p for p in plan_day(session, DAY) if p.slot.fmt == "flash")
    manifest = render_plan(plan, tmp_path, "https://eaiag.com", aspects=["1x1"], carousel=False)
    video = tmp_path / plan.key / "video-1x1.mp4"
    seconds = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
                                   capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    assert abs(seconds - 15) < 0.5
    assert "off" in json.loads((tmp_path / plan.key / "manifest.json").read_text(encoding="utf-8"))["posting"]

    session.add(Short(key=plan.key, segment=plan.slot.segment, fmt=plan.slot.fmt, brief_ids=manifest["briefs"],
                      folder=str(tmp_path / plan.key)))
    session.flush()
    with pytest.raises(service.ShortError):
        service.export_outbox(session, tmp_path / "outbox", posting_on=False)
    assert service.export_outbox(session, tmp_path / "outbox", posting_on=True) == []  # not approved yet
    service.review(session, plan.key, "Amina", approve=True)
    written = service.export_outbox(session, tmp_path / "outbox", posting_on=True)
    assert (tmp_path / "outbox" / "linkedin" / plan.key / "video-1x1.mp4").exists()
    assert len(written) == 7 and session.query(Short).one().status == "exported"


def test_abbreviations_do_not_break_sentences():
    assert sentences("Led by Minister Dr. Khalifa A. Sadek. It starts at 11:59 p.m. Eastern. Next.") == [
        "Led by Minister Dr. Khalifa A. Sadek.", "It starts at 11:59 p.m. Eastern.", "Next."]


@pytest.mark.parametrize("text, expected", [
    ("The loan is worth US$290 million over ten years.", "US$290 million"),
    ("Exports rose 10.9% in 2025.", "10.9%"),
    ("Capacity rises from 8 GW to 10 GW by 2040.", ""),       # two amounts: neither is picked
    ("The round is planned for 2028.", ""),                   # a year is not an amount
    ("Travellers must wait 21 days.", "21 days"),
    ("UBA has injected KSh2.1 billion into its Kenyan subsidiary.", "KSh2.1 billion"),  # was shown as "1 billion"
    ("Parks collected Sh323.53 billion in five months.", "Sh323.53 billion"),
    ("Construction will require CAD 626 million.", "CAD 626 million"),
    ("In Kigali, 19-year-old Olivier builds machinery.", ""),
])
def test_large_figure_is_copied_and_never_chosen_between_two(text, expected):
    assert figure_in(text) == expected and expected in text


def test_source_line_and_photo_credit(session):
    _briefs(session)
    plan = plan_day(session, DAY)[0]
    assert source_line(plan.briefs[0]).startswith("Source: Sample")
    pictures = scene_photos(plan)
    assert len(pictures) == len(plan.briefs)
    assert all(p is None or (p.credit and p.licence and b.sectors[0] in p.sectors) for p, b in zip(pictures, plan.briefs))


@pytest.mark.parametrize("aspect", list(ASPECTS))
def test_the_new_look_uses_the_website_colours(session, aspect):
    _briefs(session)
    assert (render.RED, render.INK, render.BODY) == ((0xF5, 0x10, 0x22), (0x30, 0x34, 0x3A), (0x46, 0x4C, 0x54))
    assert not hasattr(render, "GOLD") and render.HANDLE == "@eaiag1"
    plan = next(p for p in plan_day(session, DAY) if p.slot.segment == "The Deal Window")
    painter = Painter(*ASPECTS[aspect])
    for photo in (None, scene_photos(plan)[0]):       # with the map and with a photo
        for i, scene in enumerate(plan.scenes):
            painter._cache.clear()
            for t in (1 / render.INTRO_FRAMES, 0.9):  # while the words are still moving in
                painter.frame(plan, scene, i, len(plan.scenes), t, None, clock=0.5, photo=photo)
            img = painter.frame(plan, scene, i, len(plan.scenes), 1.0, None, clock=1.0, photo=photo)
            assert img.size == ASPECTS[aspect] and img.getpixel((painter.pad + 3, int(60 * painter.u))) == render.RED


# ---- The voice

@pytest.mark.parametrize("text, expected", [
    ("worth US$290 million, up 10.9%", "worth 290 million US dollars, up 10.9 percent"),
    ("KES 1.5bn and £4", "1.5 billion Kenyan shillings and 4 pounds"),
    ("a 10 GW target", "a 10 gigawatts target"),
    ("Read the full brief at eaiag.com", "Read the full brief at E, A, I, A, G, dot com"),
    ("by 11:59 p.m. EST", "by 11:59 p.m. Eastern Time"),
])
def test_amounts_and_names_are_said_properly(text, expected):
    assert voice.spoken(text) == expected


class _Tone(voice.Narrator):
    """Stands in for the 200 MB voice: one second of tone for each line."""

    def __init__(self, voices="bf_emma"):
        self.voices, self.lines = voices.split(","), []

    def say(self, text):
        np = pytest.importorskip("numpy")
        self.lines.append(text)
        return (0.3 * np.sin(np.arange(24000) * 0.06)).astype("float32"), 24000


@needs_ffmpeg
def test_the_voice_sets_the_pace_and_is_in_the_video(session, tmp_path):
    pytest.importorskip("numpy")
    _briefs(session)
    plan = next(p for p in plan_day(session, DAY) if p.slot.fmt == "flash")
    narrator = _Tone()
    manifest = render_plan(plan, tmp_path, "https://eaiag.com", aspects=["1x1"], carousel=False, narrator=narrator)
    assert len(narrator.lines) == len(plan.scenes) and all(s.seconds == 2.0 for s in plan.scenes)
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json",
                                       str(tmp_path / plan.key / "video-1x1.mp4")], capture_output=True, text=True, encoding="utf-8",
                                      check=True).stdout)["streams"]
    lengths = {s["codec_type"]: float(s["duration"]) for s in probe}
    assert abs(lengths["video"] - 2 * len(plan.scenes)) < 0.1 and abs(lengths["audio"] - lengths["video"]) < 0.2
    assert manifest["voice"] == "bf_emma" and not (tmp_path / plan.key / "voice.wav").exists()
    assert "computer voice" not in (tmp_path / plan.key / "post-linkedin.txt").read_text(encoding="utf-8")


def test_a_missing_voice_stops_the_render(tmp_path):
    with pytest.raises(voice.VoiceError, match="eaiag shorts voice"):
        voice.Narrator("bf_emma", tmp_path)
    with pytest.raises(voice.VoiceError, match="Unknown voice"):
        voice.Narrator("somebody", tmp_path)


def test_the_two_voices_take_turns_through_the_day(session, tmp_path):
    pytest.importorskip("numpy")
    _briefs(session)
    narrator, used = _Tone("bf_emma,bm_george"), []
    for plan in plan_day(session, DAY):
        narrator.narrate(plan, tmp_path / "v.wav")
        used.append(narrator.voice)
    assert used == ["bf_emma", "bm_george"] * 3 + ["bf_emma"]


def test_the_lead_story_leads_the_videos(session):
    """The editor's order, newest edition first: on 29 Dec 2026 the videos took the last stories instead."""
    for n in range(1, 6):
        session.add(Brief(headline=f"Lead story {n}", summary="The board met today.", sectors=["business"], status="published",
                          position=n, edition_id=1, approved_at=NOW, sources=[{"publisher": "Example", "url": "https://example.org/a"}]))
    session.flush()
    assert [b.position for b in plan_day(session, DAY)[0].briefs] == [1, 2, 3]


def test_videos_use_the_same_picture_matching_as_the_website(session):
    from eaiag.shorts.plan import DAILY_SLOTS, ShortPlan
    from eaiag.shorts.render import scene_photos
    stories = [Brief(headline="Kenya lists 350 projects", sectors=["investment"], countries=["Kenya"], summary="x"),
               Brief(headline="MTN Nigeria secures final approval to acquire Mafab spectrum", sectors=["tech"], countries=["Nigeria"], summary="x")]
    plan = ShortPlan(DAY, DAILY_SLOTS[0], stories)
    assert [p and p.file for p in scene_photos(plan)][1] == "telecom-tower.jpg"


def test_videos_are_called_eaiag_briefs(session):
    """Owner, 29 Dec 2026: 'Call the videos "EAIAG Briefs"'."""
    _briefs(session)
    for plan in plan_day(session, DAY):
        for channel in ("youtube", "tiktok", "instagram", "facebook", "linkedin", "x", "whatsapp"):
            text = post_text(plan, channel, "https://eaiag.com")
            assert text.startswith("EAIAG Briefs: ") and len(text if channel == "x" else "") <= 280


def test_dates_are_said_as_dates():
    from eaiag.shorts.voice import spoken
    assert spoken("after the 1 January ban") == "after the January 1st ban"
    assert spoken("from 12 May to 23 June 2027") == "from May 12th to June 23rd 2027"
    assert spoken("handled 150 March shipments and 5-10 March") == "handled 150 March shipments and 5 to 10 March"


def test_ghanaian_cedis_are_not_read_as_cents():
    from eaiag.shorts.voice import spoken
    assert spoken("rose to GH¢5,871 in October") == "rose to 5,871 Ghanaian cedis in October"


def test_shillings_and_canadian_dollars_are_said_in_full():
    from eaiag.shorts.voice import spoken
    assert spoken("KSh2.1 billion and CAD 626 million") == "2.1 billion Kenyan shillings and 626 million Canadian dollars"


@pytest.mark.parametrize("size", ["9x16", "1x1", "16x9"])
def test_every_registered_photo_can_be_drawn_at_every_moment(size):
    from eaiag import photos
    from eaiag.shorts.plan import ASPECTS
    painter = Painter(*ASPECTS[size])
    for photo in photos.load():
        for zoom in (0.0, 1 / 1800, 0.5, 1.0):
            painter._photo(photo, zoom)
