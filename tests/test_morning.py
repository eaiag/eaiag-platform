from datetime import datetime, timezone
from pathlib import Path

import yaml

from eaiag.models import Brief, Edition, Short
from eaiag.morning import due

ROOT = Path(__file__).resolve().parents[1]


def at(hour, minute=0, day=30):
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone.utc)  # EAT is three hours ahead


def story(status):
    return Brief(status=status, headline="A headline", summary="A summary.", reported_fact="", analysis="",
                 sectors=["business"], countries=[], region="global")


def edition(day):
    return Edition(slug=f"2026-12-{day}-day", kind="day", focus="News", published_at=at(4, day=day))


def test_a_missed_edition_is_due_only_in_the_morning_and_only_with_approved_stories(session):
    session.add_all([story("pending"), edition(29)])
    session.flush()
    assert due(session, at(4, 40)) == ""            # nothing approved: nothing to publish
    session.add(story("approved"))
    session.flush()
    assert due(session, at(3, 59)) == ""            # 06:59 EAT
    assert due(session, at(4, 0)) == "publish"      # 07:00 EAT, as on 30 December
    assert due(session, at(8, 59)) == "publish"
    assert due(session, at(9, 0)) == ""             # after midday approved stories wait for the next morning
    assert due(session, at(22, 30)) == ""           # 01:30 EAT the next day


def test_a_second_edition_is_never_due_and_videos_follow_the_edition(session):
    session.add_all([story("approved"), edition(30)])
    session.flush()
    assert due(session, at(4, 20)) == ""
    assert due(session, at(4, 40)) == "shorts"
    session.add(Short(key="2026-12-30-0730", segment="s", fmt="market", brief_ids=[]))
    session.flush()
    assert due(session, at(4, 40)) == "" and due(session, at(12, 0)) == ""


def test_the_backup_only_starts_the_pipeline_and_cannot_loop():
    text = (ROOT / ".github/workflows/morning.yml").read_text(encoding="utf-8")
    flow = yaml.safe_load(text)
    assert flow["permissions"] == {"contents": "read", "actions": "write"}
    assert "workflow_run.event == 'schedule'" in flow["jobs"]["check"]["if"]
    assert "approve" not in flow["jobs"]["check"]["steps"][-1]["run"].replace("approve.yml", "").replace("approval", "")
    for other in ("pipeline.yml", "approve.yml", "news.yml"):
        assert other in text and (ROOT / ".github/workflows" / other).is_file()
