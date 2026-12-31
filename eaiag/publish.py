"""Assemble editions and build the public static site.

Approved stories go live every morning at 07:00 East Africa Time (owner's concept note, Dec 2026).
The Tuesday (business and markets) and Friday (investments, procurement and deadlines) editions
also feed the newsletter. Only approved briefs are published, and the age of each story and its
deadline are checked again just before release.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sys
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jinja2 import Environment, PackageLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session, object_session

from . import freshness, photos, taxonomy
from .db import audit
from .models import Brief, Edition

log = logging.getLogger(__name__)

EAT = ZoneInfo("Africa/Nairobi")
EDITION_KINDS = {
    "tue": "Business and markets",
    "fri": "Investments, procurement and deadlines",
    "day": "World business news for Africa",
}
NEWSLETTER_KINDS = ("tue", "fri")
TARGET_BRIEFS = (5, 40)  # everything the owner approves goes out, up to 40 (owner, 29 Dec 2026)
HOME_STORIES = 60     # every story of a big edition has a place on the front page
FRESH_FRONT = 12      # an edition this big fills the front page alone; earlier stories keep their own pages (owner, 30 Dec 2026)
LEAD_STORIES = 4      # the changing lead and the top stories beside it
LATEST_STORIES = 5
BRIEFINGS = 3
HOME_DEALS = 8
DESK_PICTURES = 14    # full rows of picture stories (the first is double width); the rest follow as headlines
BIG_DAY = 16          # from this many stories, no story appears in two news sections
RELATED_STORIES = 3
# The desks on the front page (Manus V2 design) and the EAIAG sectors each one covers.
DESKS = {
    "world": ("Global Business", ()),
    "infrastructure": ("Infrastructure & Construction", ("realestate", "manufacturing")),
    "agribusiness": ("Agriculture & Agribusiness", ("farming",)),
    "energy-mining": ("Energy, Mining & Resources", ("energy", "oil", "minerals")),
    "property": ("Real Estate & Land", ("realestate", "land")),
    "logistics": ("Transport & Logistics", ("transport",)),
    "carbon": ("Carbon & Climate Finance", ("carbon", "environment")),
    "finance": ("Finance & Investment", ("business", "invest")),
    "sports-tourism": ("Sports & Tourism Impact", ("sports", "tourism", "culture", "arts")),
}
LIST_STORIES = 60


class PublishError(RuntimeError):
    pass


def edition_kind(now: datetime) -> str:
    weekday = now.astimezone(EAT).weekday()
    if weekday == 1:
        return "tue"
    if weekday == 4:
        return "fri"
    return "day"


def _aware(dt: datetime | None) -> datetime | None:
    # SQLite returns naive datetimes; they are stored in UTC.
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _plain(text: str | None) -> str:
    return _capital(re.sub(r"^\s*(?:interpretation|analysis)\s*:\s*", "", text or "", flags=re.IGNORECASE))


def asset(name: str) -> str:
    """The address of a style or script file, changed whenever its content changes, so no reader keeps an old design."""
    return f"/static/{name}?v={hashlib.sha256((Path(__file__).parent / 'static' / name).read_bytes()).hexdigest()[:10]}"


def _environment() -> Environment:
    env = Environment(loader=PackageLoader("eaiag", "templates/site"), autoescape=select_autoescape(["html", "xml"]))
    env.globals.update(sector_label=taxonomy.sector_label, labels=taxonomy.LABELS, stage_labels=taxonomy.STAGE_LABELS,
                       sectors=taxonomy.SECTORS, stages=taxonomy.STAGES, edition_day=edition_day, asset=asset)
    env.filters["eat"] = lambda dt: _aware(dt).astimezone(EAT).strftime("%d %B %Y, %H:%M EAT") if dt else ""
    env.filters["day"] = lambda d: d.strftime("%d %B %Y") if d else ""
    # Links to other sites: only http(s), whatever reached the database (defence in depth).
    env.filters["safe_url"] = lambda u: u if isinstance(u, str) and u.strip().lower().startswith(("https://", "http://")) else "#"
    env.filters["longday"] = lambda dt: f"{dt.astimezone(EAT):%A}, {dt.astimezone(EAT).day} {dt.astimezone(EAT):%B %Y}" if dt else ""
    env.filters["shortday"] = lambda dt: f"{dt.astimezone(EAT).day} {dt.astimezone(EAT):%b}" if dt else ""
    env.filters["clock"] = lambda sec: f"{sec // 60:02d}:{sec % 60:02d}"
    # "Mining and minerals" inside a line becomes "mining and minerals", but "AI" stays "AI".
    env.filters["lower_first"] = lambda t: t[:1].lower() + t[1:] if t and not t[:2].isupper() else t
    # The heading already says it is analysis, so the word is not repeated in lists.
    env.filters["plain_analysis"] = _plain
    from .dealroom import slug as _country_slug
    env.filters["country_slug"] = _country_slug
    from .translate import LANGS
    env.globals["langs"] = LANGS
    return env


@dataclass
class PublishResult:
    edition: str
    published: list[int] = field(default_factory=list)
    held: list[tuple[int, str]] = field(default_factory=list)
    warning: str = ""


def publish_edition(session: Session, site_dir: Path, site_url: str, kind: str | None = None,
                    now: datetime | None = None, actor: str = "scheduler",
                    limit: int = TARGET_BRIEFS[1]) -> PublishResult:
    now = now or datetime.now(timezone.utc)
    kind = kind or edition_kind(now)
    if kind not in EDITION_KINDS:
        raise PublishError(f"Unknown edition kind {kind}")
    slug = f"{now.astimezone(EAT).date().isoformat()}-{kind}"
    if session.scalar(select(Edition).where(Edition.slug == slug)):
        raise PublishError(f"Edition {slug} was already published; nothing was sent twice")

    today = now.astimezone(EAT).date()
    candidates = session.scalars(select(Brief).where(Brief.status == "approved").order_by(Brief.approved_at)).all()
    result = PublishResult(slug)
    ready = []
    for brief in candidates:
        if brief.deadline and brief.deadline < today:
            brief.status = "changes"
            brief.editor_note = "Held at publication: the deadline has passed."
            result.held.append((brief.id, "deadline passed"))
            continue
        if why := freshness.brief_problem(brief, now):
            brief.status = "changes"
            brief.editor_note = f"Held at publication: {why}."
            result.held.append((brief.id, why))
            continue
        ready.append(brief)
    # Newest first, so a backlog of approved stories never pushes today's news out.
    ready.sort(key=lambda b: _aware((b.item.published_at if b.item else None) or b.approved_at or now), reverse=True)
    if not ready:
        raise PublishError("No approved briefs are ready; the edition was not published")
    if kind == "fri":  # Friday leads with opportunities that have the nearest deadlines
        ready.sort(key=lambda b: (b.deadline is None, b.deadline or date.max))
    ready = ready[:limit]
    if len(ready) < TARGET_BRIEFS[0]:
        result.warning = f"Only {len(ready)} briefs; the target is {TARGET_BRIEFS[0]} to {TARGET_BRIEFS[1]}"

    edition = Edition(slug=slug, kind=kind, focus=EDITION_KINDS[kind], published_at=now)
    session.add(edition)
    session.flush()
    for brief in ready:
        brief.status = "published"
        brief.edition_id = edition.id
        result.published.append(brief.id)
    audit(session, actor, "publish_edition", f"{slug}: briefs {result.published}")
    build_site(session, site_dir, site_url, now)
    return result


def _script(brief: Brief) -> str:
    """What the reader's device reads aloud: only words already on the published page."""
    parts = [brief.headline, brief.summary, f"What it could mean for Africa. {_plain(brief.analysis)}" if brief.analysis else ""]
    return " ".join(p.strip() if p.strip().endswith((".", "?", "!")) else f"{p.strip()}." for p in parts if p and p.strip())


# The installable app is the website itself (owner, 27 Dec 2026). See docs/app.md.
MANIFEST = {
    "id": "/", "name": "EAIAG: Africa's Business Intelligence Network", "short_name": "EAIAG",
    "description": "World business news, and what it means for Africa.", "lang": "en",
    "start_url": "/", "scope": "/", "display": "standalone", "background_color": "#ffffff", "theme_color": "#f51022",
    "categories": ["news", "business"],
    "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
              {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
              {"src": "/static/icons/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
}


PHOTO_REST = timedelta(days=7)
PHOTO_REST_FROM = date(2026, 12, 31)  # editions already published keep the pictures they went out with


def _photos_by_story(briefs: list[Brief], library: list[photos.Photo]) -> dict[int, photos.Photo | None]:
    """One picture per story, never the same picture for two stories of an edition, nor one that an edition of the
    past week used (owner, 31 Dec 2026). A story with no fresh picture goes without."""
    editions: dict[int, list[Brief]] = {}
    for b in briefs:  # stories not in an edition yet come after every edition
        editions.setdefault(b.edition_id or sys.maxsize, []).append(b)
    chosen: dict[int, photos.Photo | None] = {}
    last_used: dict[str, date] = {}
    for _, stories in sorted(editions.items()):
        carried = edition_day(stories[0])
        day = carried.astimezone(EAT).date() if carried else date.max
        taken = {f for f, d in last_used.items() if day >= PHOTO_REST_FROM and day - d < PHOTO_REST}
        then = [p for p in library if p.checked < PHOTO_REST_FROM.isoformat() or p.checked <= day.isoformat()]  # new ones never change old editions
        for b in stories:
            chosen[b.id] = p = photos.pick(then, b.sectors, taken, b.headline, b.countries or [])
            if p:
                taken.add(p.file)
                last_used[p.file] = day
    return chosen


def _related(brief: Brief, front: list[Brief]) -> list[Brief]:
    """Stories about the same country first, then the same main sector."""
    def score(b: Brief) -> tuple[int, int]:
        return (len(set(b.countries or []) & set(brief.countries or [])), int(bool(brief.sectors) and brief.sectors[0] in (b.sectors or [])))
    return sorted([b for b in front if b.id != brief.id and any(score(b))], key=score, reverse=True)[:RELATED_STORIES]


def edition_day(b: Brief) -> datetime | None:
    """The day EAIAG carried the story, so one edition shows one date. The source's own date is on the story page."""
    edition = object_session(b).get(Edition, b.edition_id) if b.edition_id and object_session(b) else None
    return _aware(edition.published_at if edition else b.approved_at)


def _front_page(front: list[Brief], briefs: list[Brief], library: list[photos.Photo], today: date,
                own: dict[int, photos.Photo | None]) -> dict:
    shown_by: dict[str, int] = {}
    on_page: set[str] = set()

    def with_photo(items: list[Brief]) -> list[tuple[Brief, photos.Photo | None]]:
        out = []
        for b in items:  # a story keeps its picture; no picture serves two stories
            p = own.get(b.id)
            if p and p.file in on_page:  # each picture appears once on the page
                p = None
            if p and shown_by.setdefault(p.file, b.id) != b.id:  # an older edition's story used it: find another
                p = photos.pick(library, b.sectors, set(shown_by), b.headline, b.countries or [])
                if p:
                    shown_by[p.file] = b.id
            if p:
                on_page.add(p.file)
            out.append((b, p))
        return out

    leads, more = front[:LEAD_STORIES], front[LEAD_STORIES:]
    # Fresh headlines first: the lead stories are already at the top of the page.
    latest = sorted(more if len(more) >= 3 else front, key=lambda b: _aware((b.item.published_at if b.item else None) or b.approved_at), reverse=True)
    deals = [b for b in briefs if (b.deadline and b.deadline >= today) or (not b.deadline and b.stage in ("announced", "financing", "tender_open"))]
    deals = sorted(deals, key=lambda b: (b.deadline is None, b.deadline or date.max))[:HOME_DEALS]

    def desks_of(b: Brief) -> list[str]:
        return [k for k, (_, sectors) in DESKS.items() if set(sectors) & set(b.sectors) or (k == "world" and b.region == taxonomy.GLOBAL)]

    is_research = [b for b in front if b.item and b.item.source and b.item.source.family == "research"]
    tech = [b for b in front if "tech" in b.sectors and b not in is_research]
    if len(front) >= BIG_DAY:  # enough stories for every section, so each one appears once
        placed = {b.id for b in leads + more[:1]}  # more[0] is "Also today" beside the lead stories
        is_research = [b for b in is_research if b.id not in placed]
        tech = [b for b in tech if b.id not in placed]
        placed |= {b.id for b in tech[:4] + is_research[:3]}
        latest = [b for b in latest if b.id not in placed][:LATEST_STORIES]
        placed |= {b.id for b in latest}
    else:
        placed = {b.id for b in tech[:4] + is_research[:3]}
    desk_list = [b for b in more if b.id not in placed] or more or front
    shown = {k for b in desk_list for k in desks_of(b)}
    filled = lambda get: sorted({v for b in deals for v in get(b)})
    return {
        "leads": with_photo(leads), "more": more, "latest": latest[:LATEST_STORIES],
        "briefings": [{"brief": b, "script": _script(b), "seconds": max(10, round(len(_script(b).split()) / 2.5))} for b in front[:BRIEFINGS]],
        "tech": with_photo(tech[:4]), "research": with_photo(is_research[:3]), "deals": deals,
        "deal_filters": [("country", "All countries", [(c, c) for c in filled(lambda b: b.countries)]),
                         ("sector", "All sectors", [(k, taxonomy.sector_label(k)) for k in filled(lambda b: b.sectors)]),
                         ("stage", "All stages", [(k, taxonomy.STAGE_LABELS.get(k, k)) for k in filled(lambda b: [b.stage] if b.stage else [])])],
        "desks": [(k, label) for k, (label, _) in DESKS.items() if k in shown],
        "desk_stories": [(b, p, " ".join(desks_of(b)) or "other") for b, p in with_photo(desk_list[:DESK_PICTURES])],
        "desk_more": [(b, " ".join(desks_of(b)) or "other") for b in desk_list[DESK_PICTURES:]],
    }


def _write_search(site_dir: Path, front: list[Brief]) -> None:
    """Published stories for the search window. Built from the same list as the pages, so nothing unapproved is in it."""
    rows = [{"id": b.id, "headline": b.headline, "summary": b.summary, "sector": taxonomy.sector_label(b.sectors[0]) if b.sectors else "",
             "where": "World" if b.region == taxonomy.GLOBAL else ", ".join(b.countries) or b.region,
             "date": f"{day.astimezone(EAT):%d %B %Y}" if (day := edition_day(b)) else ""} for b in front[:500]]
    (site_dir / "stories.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8", newline="")


def build_site(session: Session, site_dir: Path, site_url: str, now: datetime | None = None, public_url: str | None = None) -> int:
    """Render every published page. Safe to run again at any time (for example after a correction)."""
    now = now or datetime.now(timezone.utc)
    env = _environment()
    from .config import get_settings
    if public_url is None:
        public_url = get_settings().public_url
    env.globals["public_url"] = public_url.rstrip("/")
    signup_url = get_settings().signup_url
    env.globals["signup_url"] = signup_url if signup_url.startswith("https://") else ""
    from . import ads as ads_module
    env.globals["ads"] = ads_module.placements(ads_module.running(session, now.astimezone(EAT).date()))
    # Without the public service there is no click counter, so sponsor links go straight to the advertiser.
    env.globals["ad_link"] = lambda ad, via="web": ads_module.go_url(public_url, ad, via) if public_url else ad.url
    site_dir.mkdir(parents=True, exist_ok=True)
    briefs = session.scalars(select(Brief).where(Brief.status == "published").order_by(Brief.approved_at.desc())).all()
    editions = session.scalars(select(Edition).order_by(Edition.published_at.desc())).all()
    by_edition: dict[int, list[Brief]] = {}
    for brief in briefs:
        by_edition.setdefault(brief.edition_id, []).append(brief)

    def write(rel: str, template: str, **context) -> None:
        context.setdefault("page", rel)
        path = site_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        # newline="" writes line endings exactly as rendered on every system (the .ics feed needs CRLF).
        path.write_text(env.get_template(template).render(site_url=site_url, built_at=now, **context), encoding="utf-8", newline="")

    today = now.astimezone(EAT).date()
    # Home: the latest morning first. Within it the editor's own order, then world news, newest first (owner, Dec 2026).
    front = sorted(briefs, key=lambda b: (b.edition_id or 0, bool(b.position), -(b.position or 0), b.region == taxonomy.GLOBAL,
                                          _aware((b.item.published_at if b.item else None) or b.approved_at or now)), reverse=True)
    library = photos.load()
    own = _photos_by_story(front, library)
    newest = [b for b in front if b.edition_id == front[0].edition_id] if front else []
    alone = len(newest) >= FRESH_FRONT
    home = (newest if alone else front)[:HOME_STORIES]
    write("index.html", "index.html", **_front_page(home, home if alone else briefs, library, today, own))
    _write_search(site_dir, front)
    from . import translate
    translations = translate.approved_for(session, [b.id for b in briefs])
    for brief in briefs:
        write(f"brief/{brief.id}.html", "brief.html", brief=brief, translations=translations.get(brief.id, {}),
              photo=own.get(brief.id), related=_related(brief, front))
    for lang in translate.LANGS:
        done = [(b, translations[b.id][lang]) for b in briefs if lang in translations.get(b.id, {})]
        for b, t in done:
            write(f"{lang}/brief/{b.id}.html", "brief_translated.html", brief=b, t=t, lang=lang,
                  ui=translate.UI[lang], others=translations[b.id])
        write(f"{lang}/index.html", "lang_index.html", items=done[:60], lang=lang, ui=translate.UI[lang])
    for edition in editions:
        in_edition = by_edition.get(edition.id, [])
        if edition.kind == "fri":  # same order as when published: nearest deadline first, whatever the clock resolution
            in_edition = sorted(in_edition, key=lambda b: (b.deadline is None, b.deadline or date.max))
        write(f"edition/{edition.slug}.html", "edition.html", edition=edition, briefs=in_edition)
        write(f"edition/{edition.slug}-email.html", "email.html", edition=edition, briefs=in_edition)
    write("editions.html", "editions.html", editions=editions)
    for key in taxonomy.SECTORS:
        write(f"sector/{key}.html", "sector.html", key=key, briefs=[b for b in briefs if key in b.sectors])
    write("sectors.html", "sectors.html", rows=[(key, taxonomy.sector_label(key), len([b for b in briefs if key in b.sectors]))
                                               for key in taxonomy.SECTORS])
    write("world.html", "world.html", briefs=[b for b in front if b.region == taxonomy.GLOBAL][:LIST_STORIES])
    write("africa.html", "africa.html", briefs=[b for b in front if b.region != taxonomy.GLOBAL][:LIST_STORIES])
    write("opportunities.html", "opportunities.html",
          briefs=sorted([b for b in briefs if b.stage in ("announced", "financing", "tender_open")],
                        key=lambda b: (b.deadline is None, b.deadline or date.max)), today=now.astimezone(EAT).date())
    write("standards.html", "standards.html", corrected=[b for b in briefs if b.corrections])
    from . import dealroom
    events = dealroom.upcoming_events(session, today)
    listings = dealroom.live_listings(session)
    open_opps = [b for b in briefs if b.deadline and b.deadline >= today]
    country_rows = []
    for country in dealroom.african_countries():
        cb = [b for b in briefs if country in b.countries]
        ce = [e for e in events if e.country == country]
        cl = [x for x in listings if x.country == country]
        write(f"country/{dealroom.slug(country)}.html", "country.html", country=country, region=taxonomy.COUNTRIES[country],
              briefs=cb, events=ce, listings=cl, today=today)
        country_rows.append((country, dealroom.slug(country), taxonomy.COUNTRIES[country], len(cb), len([b for b in open_opps if country in b.countries])))
    write("countries.html", "countries.html", rows=country_rows)
    write("events.html", "events.html", events=events)
    write("events.ics", "events.ics", body=dealroom.ics(events, site_url, now))
    write("dealroom.html", "dealroom.html", listings=listings)
    write("diaspora.html", "diaspora.html", briefs=[b for b in briefs if dealroom.is_diaspora(b)][:40],
          listings=[x for x in listings if x.diaspora], events=[e for e in events if e.diaspora])
    write("privacy.html", "privacy.html")
    if not public_url:
        write("newsletter.html", "newsletter.html", countries=sorted(taxonomy.COUNTRIES))
    import segno
    write("app.html", "app.html", app_qr=segno.make(f"{site_url.rstrip('/')}/app", error="m").svg_inline(
        scale=5, border=2, dark="#30343a", svgclass=None, lineclass=None))
    write("offline.html", "offline.html")
    (site_dir / "manifest.webmanifest").write_text(json.dumps(MANIFEST, indent=1), encoding="utf-8", newline="")
    write("_redirects", "_redirects")  # Cloudflare Pages short links
    rss_items = [(b, format_datetime(_aware(b.approved_at) or now)) for b in briefs[:30]]
    write("feed.xml", "feed.xml", items=rss_items, now_rfc=format_datetime(now))
    static = Path(__file__).parent / "static"
    shutil.copytree(static, site_dir / "static", dirs_exist_ok=True)
    (site_dir / "static" / "sw.js").replace(site_dir / "sw.js")  # it can only look after pages below its own address
    log.info("Built %d briefs and %d editions into %s", len(briefs), len(editions), site_dir)
    return len(briefs)
