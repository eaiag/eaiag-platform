"""The V2 design (owner, 27 Dec 2026): lead stories, story pages, licensed photos only, and the World Bank reader."""

import json
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from conftest import NOW
from eaiag import freshness, photos, taxonomy
from eaiag.apis import worldbank
from eaiag.models import Ad, Brief, Item, Source
from eaiag.publish import build_site
from eaiag.review import blocker
from eaiag.sources import read_registry
from eaiag.workflow import WorkflowError, approve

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


def _part(html, start, end="</section>"):
    html = html[html.index(start):]
    return html[:html.index(end)]


def test_front_page_follows_the_manus_layout(session, tmp_path):
    stories = _stories(session, 7, stage="announced")
    stories[1].sectors = ["tech"]
    session.flush()
    home = _build(session, tmp_path)("index.html")
    order = [home.index(x) for x in ('data-hero', 'id="briefings"', 'id="latest"', 'id="ai"', 'id="deals"', 'id="desks"', 'id="advertise"', "site-footer")]
    assert order == sorted(order)
    hero = _part(home, "data-hero")
    assert hero.count('class="hero-slide"') == 4 and hero.count("hidden") >= 3 and "Pause story rotation" in hero
    assert all(f"SAMPLE story {n}" in hero for n in range(5)) and "Also today" in hero


def test_without_the_script_every_story_is_still_a_link(session, tmp_path):
    stories = _stories(session, 6)
    page = _build(session, tmp_path)
    home = page("index.html")
    assert all(f'href="/brief/{b.id}.html"' in home for b in stories) and "<noscript><nav" in home
    assert "html:not(.js)" in page("static/v2.css")     # controls that need the script are hidden without it


def test_one_story_needs_no_rotation(session, tmp_path):
    _stories(session, 1)
    home = _build(session, tmp_path)("index.html")
    assert "data-pause" not in home and "Top stories" not in home and "SAMPLE story 0" in home


def test_empty_front_page_says_so(session, tmp_path):
    home = _build(session, tmp_path)("index.html")
    assert "The first stories have not been published yet." in home and 'id="briefings"' not in home


def test_no_sample_or_unavailable_panels(session, tmp_path):
    """Manus panels that had only sample or missing data stay off until there is real, permitted content."""
    _stories(session, 6)
    home = _build(session, tmp_path)("index.html").lower()
    for word in ("demo", "unavailable", "yahoo", "lorem", "meridian corridor", 'id="markets"', 'id="watch"'):
        assert word not in home, word


def test_audio_reads_only_the_published_words(session, tmp_path):
    _stories(session, 5)
    audio = _part(_build(session, tmp_path)("index.html"), 'id="briefings"')
    assert audio.count("data-track=") == 3
    assert 'data-script="SAMPLE story 0. Summary 0. What it could mean for Africa. Could help."' in audio


def test_search_holds_published_stories_only(session, tmp_path):
    published = _stories(session, 3)
    session.add(Brief(item_id=published[0].item_id, headline="SECRET draft", summary="x", checks=[], status="pending"))
    session.flush()
    rows = json.loads(_build(session, tmp_path)("stories.json"))
    assert [r["id"] for r in rows] and {r["headline"] for r in rows} == {f"SAMPLE story {n}" for n in range(3)}


def test_sponsor_is_labelled_on_the_front_page(session, tmp_path):
    _stories(session, 5)
    session.add(Ad(code="a1", advertiser="SAMPLE Bank", title="SAMPLE offer", url="https://bank.example", slot="home", status="live"))
    session.flush()
    ad = _part(_build(session, tmp_path)("index.html"), 'class="ad-section"')
    assert "Sponsored · SAMPLE Bank" in ad and "SAMPLE offer" in ad and 'rel="sponsored noopener"' in ad


def test_deal_window_nearest_first_and_never_closed_ones(session, tmp_path):
    late, soon, closed = _stories(session, 3, stage="tender_open")
    late.deadline, soon.deadline, closed.deadline = date(2027, 3, 1), date(2027, 1, 5), date(2026, 12, 1)
    session.flush()
    table = _part(_build(session, tmp_path)("index.html"), 'class="deal-table"')
    assert table.index("05 January 2027") < table.index("01 March 2027") and "01 December 2026" not in table


def test_story_page_keeps_four_parts_and_has_its_own_address(session, tmp_path):
    first, second = _stories(session, 2)
    page = _build(session, tmp_path)(f"brief/{first.id}.html")
    order = [page.index(x) for x in ("Summary 0</p>", "Read the full story at Example News", "Reported fact", "Who says what", "Our analysis")]
    assert order == sorted(order)
    assert f'<link rel="canonical" href="https://eaiag.example/brief/{first.id}">' in page
    assert '<meta property="og:title" content="SAMPLE story 0 | EAIAG">' in page and 'content="article"' in page
    assert "https://wa.me/?text=SAMPLE%20story%200" in page
    related = page.split('class="story-list related"')[1]
    assert f"/brief/{second.id}.html" in related and f"/brief/{first.id}.html" not in related


def test_pages_load_nothing_from_other_sites(session, tmp_path):
    _stories(session, 5)
    page = _build(session, tmp_path)
    for html in (page("index.html"), page("world.html")):
        assert not re.findall(r'<(?:link rel="(?:stylesheet|preload)"|img|script|iframe)[^>]*(?:href|src)="https?:', html)
    css = page("static/site.css")
    fonts = re.findall(r"url\(/static/(fonts/[^)]+)\)", css)
    assert len(fonts) == 7 and all((tmp_path / "static" / f).is_file() for f in fonts)


def test_exact_manus_colours_and_fonts():
    for name in ("v2.css", "site.css"):
        css = (ROOT / "eaiag/static" / name).read_text(encoding="utf-8").lower().replace(" ", "")
        for value in ("#f51022", "#30343a", "#464c54", "#f4f6f7", "#ffffff", "sourceserif4"):
            assert value in css, (name, value)
        for old in ("#db0011", "#1d1d1b", "#f2a900", "#8a5a00", "intertight"):
            assert old not in css, (name, old)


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


def test_every_sector_has_a_picture():
    """Stories without a picture left an empty grey box on the front page (owner, 29 Dec 2026)."""
    library = photos.load()
    assert [s for s in taxonomy.SECTORS if photos.pick(library, [s]) is None] == []


def test_a_refinery_story_does_not_get_solar_panels():
    library = photos.load()
    assert "refinery" in photos.pick(library, ["minerals", "energy", "farming"], text="Consortium plans a refinery").file
    assert "solar" in photos.pick(library, ["energy"], text="New solar plant opens").file


def test_a_lead_without_a_picture_shows_its_sector_and_never_an_empty_box(session, tmp_path, monkeypatch):
    library = photos.load(*_library(tmp_path, ENTRY))       # one picture for three leads
    monkeypatch.setattr(photos, "load", lambda: library)
    _stories(session, 3)
    html = _build(session, tmp_path / "site")("index.html")
    boxes = re.findall(r'<div class="hero-photo-none">(.*?)</div>', html)
    assert len(boxes) == 2 and all(re.fullmatch(r"<span>[^<]+</span>", b) for b in boxes)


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


# ---- "Keep Manus badge off and making sure everything else works" (owner, 27 Dec 2026)

def test_no_manus_badge_script_or_name_on_any_page(session, tmp_path):
    _stories(session, 5)
    _build(session, tmp_path)
    served = [f for f in tmp_path.rglob("*") if f.suffix in (".html", ".css", ".js", ".json", ".xml", ".txt")]
    assert len(served) > 10
    assert [f.name for f in served if "manus" in f.read_text(encoding="utf-8").lower()] == []


def test_shorts_job_installs_what_it_needs():
    steps = yaml.safe_load((ROOT / ".github/workflows/pipeline.yml").read_text(encoding="utf-8"))["jobs"]["run"]["steps"]
    run = next(s["run"] for s in steps if s.get("name") == "Render Shorts")
    assert run.index("apt-get update") < run.index("ffmpeg") < run.index('".[shorts,voice]"') < run.index("eaiag shorts voice") < run.index("eaiag shorts render")


def test_old_draft_with_cut_off_wording_cannot_be_approved(session):
    good, bad = _stories(session, 2)
    for b in (good, bad):
        b.status = "pending"
    bad.analysis = "The source text was truncated, so details are missing."  # saved checks are empty: drafted before the rule
    assert blocker(good, NOW) == "" and "cut off" in blocker(bad, NOW)
    with pytest.raises(WorkflowError, match="cut off"):
        approve(session, bad, "owner", now=NOW)
    approve(session, good, "owner", now=NOW)


@pytest.mark.parametrize("text, expected", [
    ("The port is due to open on 15 March 2027", None),
    ("The minister is due in Kampala on 15 March 2027", None),
    ("Bids for the road are due to start on 15 March 2027", None),
    ("Applications are due by 15 March 2027", date(2027, 3, 15)),
    ("Proposals due 2027-03-15", date(2027, 3, 15)),
    ("Due date: 15 March 2027", date(2027, 3, 15)),
    ("Closing date 15 March 2027", date(2027, 3, 15)),
])
def test_due_is_a_deadline_only_for_something_handed_in(text, expected):
    assert freshness.stated_deadline(text) == expected


def test_pictures_respect_the_country_and_keep_to_their_story():
    library = photos.load()
    pick = lambda *a, **k: (photos.pick(library, *a, **k) or type("none", (), {"file": None})).file
    assert pick(["invest"], text="Kenya seeks investors", countries=["Kenya"]) == "nairobi-expressway.jpg"
    assert pick(["oil"], text="Sahara gas link", countries=["Nigeria", "Niger", "Algeria"]) == "map-sahara-gas-route.jpg"
    assert pick(["oil"], text="New gas field", countries=["Algeria"]) is None  # no Turkish or American refinery, and no route map
    assert pick(["farming", "business"], text="Why food could cost more") == "rice-harvest-nigeria.jpg"
    assert pick(["realestate"], text="Offices in Lagos", countries=["Nigeria"]) is None  # not Johannesburg or London


def test_editor_order_leads_and_headlines_are_not_repeated_in_latest(session, tmp_path):
    briefs = _stories(session, 7)
    order = [briefs[5], briefs[2], briefs[6], briefs[0], briefs[1], briefs[3], briefs[4]]
    for n, b in enumerate(order, 1):
        b.position = n
    page = _build(session, tmp_path)("index.html")
    hero = page[page.index("data-hero"):page.index('id="briefings"')]
    assert [hero.index(b.headline) for b in order[:4]] == sorted(hero.index(b.headline) for b in order[:4])
    latest = page[page.index('id="latest"'):page.index('class="editorial-field"')]
    assert not any(b.headline in latest for b in order[:4]) and all(b.headline in latest for b in order[4:])


def test_a_big_edition_shows_every_story_once_in_the_news_sections(session, tmp_path):
    briefs = _stories(session, 40)
    for n, b in enumerate(briefs, 1):
        b.position = n
    page = _build(session, tmp_path)("index.html")
    hero = page[page.index("data-hero"):page.index('id="briefings"')]
    news = page[page.index('id="latest"'):page.index('id="advertise"')]
    if 'id="deals"' in news:  # the Deal Window is an index of opportunities, not a news section
        news = news[:news.index('id="deals"')] + news[news.index('id="desks"'):]
    for b in briefs:
        link = f'href="/brief/{b.id}.html"'
        assert (link in hero) != (link in news), b.headline
        assert news.count(f">{b.headline}<") <= 1


def test_launch_pictures_match_their_stories():
    library = photos.load()
    pick = lambda *a, **k: photos.pick(library, *a, **k).file
    assert pick(["business", "invest"], text="European Union closes recovery fund") == "eu-flags-strasbourg.jpg"
    assert pick(["business"], text="Dollar approaches its strongest year") == "dollar-notes.jpg"
    assert pick(["farming"], text="Uganda's cassava starch factory", countries=["Uganda"]) == "cassava-roots.jpg"
    assert pick(["energy"], text="Eskom reports", countries=["South Africa"]) == "power-lines-south-africa.jpg"


def test_one_edition_shows_one_date_and_the_story_page_keeps_the_source_date(session, tmp_path):
    """Owner, 29 Dec 2026: "All articles have different dates on them"."""
    from datetime import timedelta
    briefs = _stories(session, 8)
    for n, b in enumerate(briefs):
        b.item.published_at = b.approved_at - timedelta(days=n % 6)
    page = _build(session, tmp_path)
    shown = set(re.findall(r"<small>(?:[^<]*· )?(\d{1,2} [A-Z][a-z]{2})\b", page("index.html"))) | set(re.findall(r'ticker-time">([^<]+)<', page("index.html")))
    assert len(shown) == 1
    assert f"Published by the source on {briefs[5].item.published_at:%d %B %Y}" in page(f"brief/{briefs[5].id}.html")


def test_no_advertising_price_on_the_front_page(session, tmp_path):
    """Owner, 29 Dec 2026: "Also remove the $50 publishing fee"."""
    _stories(session, 5)
    page = _build(session, tmp_path)("index.html")
    advert = page[page.index('id="advertise"'):]
    assert "Email the commercial desk" in advert and "US$" not in advert


def test_a_full_new_edition_has_the_front_page_to_itself(session, tmp_path):
    """Yesterday's stories came up again in the new edition (owner, 30 Dec 2026). They keep their own pages."""
    from eaiag.models import Edition
    old, new = (Edition(slug=f"2026-12-{d}-day", kind="day", focus="World", published_at=NOW) for d in (29, 30))
    session.add_all([old, new])
    session.flush()
    briefs = _stories(session, 14)
    for n, b in enumerate(briefs):
        b.edition_id = old.id if n < 2 else new.id
    session.flush()
    build_site(session, tmp_path / "site", "https://eaiag.com", NOW)
    home = (tmp_path / "site" / "index.html").read_text(encoding="utf-8")
    assert all(f"/brief/{b.id}.html" in home for b in briefs[2:])
    assert not any(f"/brief/{b.id}.html" in home for b in briefs[:2])
    assert all((tmp_path / "site" / "brief" / f"{b.id}.html").exists() for b in briefs[:2])
    briefs[2].edition_id = briefs[3].edition_id = old.id    # a small edition still shows earlier stories below it
    session.flush()
    build_site(session, tmp_path / "small", "https://eaiag.com", NOW)
    assert f"/brief/{briefs[0].id}.html" in (tmp_path / "small" / "index.html").read_text(encoding="utf-8")


def test_every_page_has_a_share_menu_for_its_own_address(session, tmp_path):
    """"We need share option on the desktop website version" (owner, 30 Dec 2026). The links work without the script."""
    b = _stories(session, 1)[0]
    page = _build(session, tmp_path)
    home, story = _part(page("index.html"), '<details class="share-menu">', "</details>"), _part(page(f"brief/{b.id}.html"), '<details class="share-menu">', "</details>")
    for name in ("WhatsApp", "Facebook", "LinkedIn", ">X<", "Email", "Copy link"):
        assert name in home and name in story
    assert 'data-copy="https://eaiag.example/"' in home and f'data-copy="https://eaiag.example/brief/{b.id}"' in story


def test_a_picture_rests_for_a_week_and_old_editions_keep_theirs(session):
    """Owner, 31 Dec 2026: "The Kenya image has appeared three times"."""
    from datetime import datetime, timezone
    from eaiag import photos
    from eaiag.models import Brief, Edition
    from eaiag.publish import _photos_by_story

    def photo(name, checked="2026-12-01"):
        return photos.Photo(file=name, alt="a", shows="s", credit="c", licence="Pexels License", source_url="https://x.example",
                            checked=checked, width=10, height=10, sectors=("land",))
    stories = {}
    for month, day in ((12, 29), (12, 30), (12, 31), (1, 6)):
        year = 2027 if month == 1 else 2026
        e = Edition(slug=f"{year}-{month}-{day}-day", kind="day", focus="News", published_at=datetime(year, month, day, 4, tzinfo=timezone.utc))
        session.add(e)
        session.flush()
        stories[day] = b = Brief(status="published", headline="Land story", summary="", reported_fact="", analysis="",
                                 sectors=["land"], countries=["Kenya"], region="global", edition_id=e.id)
        session.add(b)
    session.flush()
    newest_first = [stories[d] for d in (6, 31, 30, 29)]
    file = lambda library: {d: (p := _photos_by_story(newest_first, library)[b.id]) and p.file for d, b in stories.items()}
    kenya, new = photo("kenya.jpg"), photo("new.jpg", "2026-12-31")
    assert file([kenya]) == {29: "kenya.jpg", 30: "kenya.jpg", 31: None, 6: "kenya.jpg"}   # rests until a week has passed
    assert file([new, kenya]) == {29: "kenya.jpg", 30: "kenya.jpg", 31: "new.jpg", 6: "kenya.jpg"}
