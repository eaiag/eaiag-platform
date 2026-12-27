"""The V2 design (owner, 27 Dec 2026): lead stories, story pages, licensed photos only, and the World Bank reader."""

import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from conftest import NOW
from eaiag import photos
from eaiag.apis import worldbank
from eaiag.models import Ad, Brief, Item, Source
from eaiag.publish import build_site
from eaiag.sources import read_registry

ROOT = Path(__file__).parent.parent


def _stories(session, count, **extra):
    src = Source(key="t", name="T", url="https://t.example", permitted_use="test")
    session.add(src)
    session.flush()
    made = []
    for n in range(count):
        item = Item(source_id=src.id, url=f"https://t.example/{n}", title=f"SAMPLE {n}", summary="", content_hash=str(n),
                    published_at=NOW - timedelta(hours=n))
        session.add(item)
        session.flush()
        b = Brief(item_id=item.id, headline=f"SAMPLE story {n}", summary=f"Summary {n}", reported_fact="Fact.", claim="Claim.",
                  analysis="Interpretation: could help.", checks=[], sectors=["transport"], region="Global Markets", status="published",
                  approved_at=NOW, sources=[{"title": "x", "url": item.url, "publisher": "Example News"}], **extra)
        session.add(b)
        made.append(b)
    session.flush()
    return made


def _build(session, tmp_path):
    build_site(session, tmp_path, "https://eaiag.example", NOW, public_url="")
    return lambda p: (tmp_path / p).read_text(encoding="utf-8")


def test_front_page_has_four_leads_then_the_rest_once_each(session, tmp_path):
    stories = _stories(session, 6)
    home = _build(session, tmp_path)("index.html")
    assert home.count('class="lead-story ') == 4 and 'class="lead-stage n4"' in home
    feed, latest = home.split("<h2>Latest</h2>")
    assert [f"/brief/{b.id}.html" in latest for b in stories] == [False] * 4 + [True] * 2
    assert "<script" not in home and "<video" not in home       # the rotation is CSS only
    assert 'id="lead-auto" checked' in home and home.count('type="radio"') == 5


def test_one_story_needs_no_rotation(session, tmp_path):
    _stories(session, 1)
    home = _build(session, tmp_path)("index.html")
    assert 'type="radio"' not in home and "Top stories" not in home and "SAMPLE story 0" in home


def test_empty_front_page_says_so(session, tmp_path):
    assert "The first stories have not been published yet." in _build(session, tmp_path)("index.html")


def test_sponsor_is_labelled_on_the_front_page(session, tmp_path):
    _stories(session, 5)
    session.add(Ad(code="a1", advertiser="SAMPLE Bank", title="SAMPLE offer", url="https://bank.example", slot="home", status="live"))
    session.flush()
    home = _build(session, tmp_path)("index.html")
    assert "Sponsored · SAMPLE Bank" in home and home.index("Top stories") < home.index("SAMPLE offer") < home.index("<h2>Latest</h2>")


def test_open_opportunities_nearest_first_and_never_closed_ones(session, tmp_path):
    late, soon, closed = _stories(session, 3, stage="tender_open")
    late.deadline, soon.deadline, closed.deadline = date(2027, 3, 1), date(2027, 1, 5), date(2026, 12, 1)
    session.flush()
    table = _build(session, tmp_path)("index.html").split('class="opp-table"')[1]
    assert table.index("05 January 2027") < table.index("01 March 2027") and "01 December 2026" not in table


def test_story_page_keeps_four_parts_and_has_its_own_address(session, tmp_path):
    first, second = _stories(session, 2)
    page = _build(session, tmp_path)(f"brief/{first.id}.html")
    order = [page.index(x) for x in ("Summary 0</p>", "Read the full story at Example News", "Reported fact", "Official claim", "Our analysis")]
    assert order == sorted(order)
    assert f'<link rel="canonical" href="https://eaiag.example/brief/{first.id}">' in page
    assert '<meta property="og:title" content="SAMPLE story 0 | EAIAG">' in page and 'content="article"' in page
    assert "https://wa.me/?text=SAMPLE%20story%200" in page
    related = page.split('class="related"')[1]
    assert f"/brief/{second.id}.html" in related and f"/brief/{first.id}.html" not in related


def test_pages_load_nothing_from_other_sites(session, tmp_path):
    _stories(session, 5)
    page = _build(session, tmp_path)
    for html in (page("index.html"), page("world.html")):
        assert not re.findall(r'<(?:link rel="(?:stylesheet|preload)"|img|script)[^>]*(?:href|src)="https?:', html)
    css = page("static/site.css")
    fonts = re.findall(r"url\(/static/(fonts/[^)]+)\)", css)
    assert len(fonts) == 5 and all((tmp_path / "static" / f).is_file() for f in fonts)


def _contrast(a, b):
    def lum(h):
        v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_approved_colours_and_readable_text():
    css = (ROOT / "eaiag/static/site.css").read_text(encoding="utf-8")
    colour = dict(re.findall(r"--(\w+):(#[0-9a-f]{6})", css))
    assert (colour["bg"], colour["soft"], colour["ink"], colour["ink2"], colour["red"]) == ("#ffffff", "#f4f6f7", "#30343a", "#464c54", "#f51022")
    for text in ("ink", "ink2", "mute", "redt", "goldt"):
        assert min(_contrast(colour[text], colour["bg"]), _contrast(colour[text], colour["soft"])) >= 4.5, text
    assert _contrast("#ffffff", colour["redt"]) >= 4.5


# ---- Photos

ENTRY = {"file": "port.jpg", "alt": "Ship", "shows": "a container port", "credit": "Photo by A on Unsplash", "licence": "Unsplash License",
         "source_url": "https://unsplash.com/photos/x", "checked": "2026-12-27", "width": 1200, "height": 900, "sectors": ["transport"]}


def _library(tmp_path, *entries, files=("port.jpg",)):
    folder = tmp_path / "photos"
    folder.mkdir()
    for f in files:
        (folder / f).write_bytes(b"x")
    register = tmp_path / "photos.yaml"
    register.write_text(yaml.safe_dump({"photos": list(entries)}), encoding="utf-8")
    return register, folder


def test_the_real_photo_register_is_valid():
    photos.load()


@pytest.mark.parametrize("change", [{"licence": "Unsplash+"}, {"licence": "CC BY-NC 4.0"}, {"source_url": ""}, {"credit": ""},
                                    {"file": "../port.jpg"}, {"file": "gone.jpg"}, {"sectors": ["nonsense"]}])
def test_unlicensed_or_incomplete_photos_stop_the_build(tmp_path, change):
    with pytest.raises(photos.PhotoError):
        photos.load(*_library(tmp_path, {**ENTRY, **change}))


def test_a_photo_with_no_entry_stops_the_build(tmp_path):
    with pytest.raises(photos.PhotoError, match="stray.jpg"):
        photos.load(*_library(tmp_path, ENTRY, files=("port.jpg", "stray.jpg")))


def test_photo_is_matched_by_sector_credited_and_never_repeated_in_the_leads(session, tmp_path, monkeypatch):
    library = photos.load(*_library(tmp_path, ENTRY))
    assert photos.pick(library, ["health"]) is None
    monkeypatch.setattr(photos, "load", lambda: library)
    first = _stories(session, 3)[0]
    page = _build(session, tmp_path / "site")
    assert page("index.html").count("/static/photos/port.jpg") == 1
    story = page(f"brief/{first.id}.html")
    assert "Library photo: a container port. Photo by A on Unsplash" in story
    assert '<meta property="og:image" content="https://eaiag.example/static/photos/port.jpg">' in story


# ---- Codex integration review: World Bank projects, and 17 new sources that stay off

def test_worldbank_projects_and_notices_link_to_their_own_pages():
    project = {"id": "P1", "project_name": "SAMPLE roads", "countryshortname": "Kenya", "totalamt": "250,000,000",
               "lendinginstr": "Investment Project Financing", "boardapprovaldate": "2026-06-10T00:00:00Z",
               "url": "https://projects.worldbank.org/en/projects-operations/procurement-detail/P1"}
    e = worldbank(json.dumps({"projects": {"P1": project}}).encode())[0]
    assert e.link.endswith("/project-detail/P1") and "Commitment: USD 250,000,000." in e.summary and e.published.date() == date(2026, 6, 10)
    notice = worldbank(json.dumps({"procnotices": [{"id": "OP1", "bid_description": "SAMPLE", "project_name": "x"}]}).encode())[0]
    assert notice.link.endswith("/procurement-detail/OP1") and "Commitment" not in notice.summary


def test_new_sources_are_registered_but_off():
    entries = {e["key"]: e for e in read_registry(ROOT / "sources.yaml")}
    new = ["us-dfc-news", "us-ita-trade-gov", "gdelt-west-na-africa-fdi", "openalex-africa-rd-2026", "worldbank-projects-africa-api",
           "propertywheel-za", "african-business", "nairametrics", "businessday-ng", "moneyweb-za", "disruptafrica-current", "weetracker",
           "techcrunch", "crunchbase-news", "mit-news", "phys-org", "sciencedaily-tech"]
    assert not [k for k in new if entries[k]["active"]]  # when the owner approves one, take it off this list
