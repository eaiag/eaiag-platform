"""The news desk may only create drafts, and every story still passes the usual checks (owner, 29 Dec 2026)."""

from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from eaiag import taxonomy
from eaiag.models import Brief
from eaiag.newsdesk import latest_file, load_file, report
from eaiag.workflow import WorkflowError, approve

ROOT = Path(__file__).parents[1]
NOW = datetime(2026, 12, 29, 6, tzinfo=timezone.utc)


def _story(**changes):
    story = yaml.safe_load((ROOT / "docs/examples/edition.yaml").read_text(encoding="utf-8"))["stories"][0]
    source = {**story["source"], **changes.pop("source", {})}
    return {**story, "source": source, **changes}


def _load(session, tmp_path, *stories):
    path = tmp_path / "2026-12-29.yaml"
    path.write_text(yaml.safe_dump({"stories": list(stories)}, allow_unicode=True), encoding="utf-8")
    return load_file(session, path, NOW)


def test_example_loads_as_a_draft_in_order_and_is_never_approved(session, tmp_path):
    second = _story(headline="Second story", source={"url": "https://example.org/2"})
    result = _load(session, tmp_path, _story(), second)
    briefs = [session.get(Brief, i) for i, _, _ in result.loaded]
    assert not result.refused and [b.position for b in briefs] == [1, 2]
    assert {b.status for b in briefs} == {"pending"} and not any(b.approved_by for b in briefs)
    assert briefs[0].ai_model == "ChatGPT" and briefs[0].stage == "tender_open" and briefs[0].countries == ["Kenya"]
    approve(session, briefs[0], "owner", now=NOW)


def test_figure_missing_from_the_notes_blocks_approval(session, tmp_path):
    result = _load(session, tmp_path, _story(facts="The store costs $77 million."))
    assert "Figures not found" in report(result, "x")
    with pytest.raises(WorkflowError):
        approve(session, session.get(Brief, result.loaded[0][0]), "owner", now=NOW)


@pytest.mark.parametrize("changes, reason", [
    ({"deadline": None, "source": {"published": datetime(2026, 12, 18).date()}}, "older than 7 days"),
    ({"source": {"url": "http://example.org/a"}}, "https"),
    ({"source": {"url": "javascript:alert(1)"}}, "https"),
    ({"sectors": ["gossip"]}, "sectors"),
    ({"countries": ["Atlantis"]}, "Atlantis"),
    ({"status": "approved"}, "unknown field"),
    ({"notes": ""}, "missing: notes"),
])
def test_bad_story_is_refused_with_a_reason_and_the_rest_still_load(session, tmp_path, changes, reason):
    result = _load(session, tmp_path, _story(**changes), _story(headline="Good one", source={"url": "https://example.org/good"}))
    assert reason in result.refused[0][1] and [h for _, h, _ in result.loaded] == ["Good one"]


def test_changed_story_loses_its_approval_and_published_one_is_left_alone(session, tmp_path):
    first = _load(session, tmp_path, _story()).loaded[0][0]
    approve(session, session.get(Brief, first), "owner", now=NOW)
    again = _load(session, tmp_path, _story(headline="New words"))
    brief = session.get(Brief, first)
    assert again.loaded[0][0] == first and (brief.status, brief.approved_by, brief.headline) == ("pending", "", "New words")
    brief.status = "published"
    assert "already published" in _load(session, tmp_path, _story(headline="Later")).refused[0][1] and brief.headline == "New words"


def test_newest_dated_file_is_used_and_other_files_ignored(tmp_path):
    for name in ("2026-12-28.yaml", "2026-12-30.yaml", "zz.yaml", "REPORT.md"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    assert latest_file(tmp_path).name == "2026-12-30.yaml"


def test_job_cannot_approve_or_publish_and_runs_the_code_from_main():
    text = (ROOT / ".github/workflows/news.yml").read_text(encoding="utf-8")
    steps = yaml.safe_load(text)["jobs"]["load"]["steps"]
    assert steps[0]["with"]["ref"] == "main" and "review approve" not in text and "eaiag publish" not in text and " site site" not in text
    assert "ANTHROPIC" not in text
    pipeline = (ROOT / ".github/workflows/pipeline.yml").read_text(encoding="utf-8")
    assert 'cron: "0 19' not in pipeline  # ChatGPT writes the news now


def test_guide_lists_every_sector():
    guide = (ROOT / "docs/news-desk.md").read_text(encoding="utf-8")
    assert all(k in guide for k in taxonomy.SECTORS)


def test_one_file_of_forty_goes_out_whole_and_in_order(session, tmp_path):
    from eaiag.publish import publish_edition
    names = [f"Exporters watch port {chr(65 + n // 20)}{chr(97 + n % 20)}" for n in range(40)]
    stories = [_story(headline=h, source={"url": f"https://example.org/{n}"}) for n, h in enumerate(names)]
    loaded = _load(session, tmp_path, *stories).loaded
    assert len(loaded) == 40
    for i, _, _ in loaded:
        approve(session, session.get(Brief, i), "owner", now=NOW)
    result = publish_edition(session, tmp_path / "site", "https://eaiag.example", now=NOW)
    assert len(result.published) == 40
    page = (tmp_path / "site/index.html").read_text(encoding="utf-8")
    assert all(f"/brief/{i}.html" in page for i, _, _ in loaded)
    leads = page[page.index("data-hero"):page.index('id="briefings"')]
    assert [leads.index(h) for h in names[:4]] == sorted(leads.index(h) for h in names[:4])
