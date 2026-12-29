"""The news desk: ChatGPT writes an edition as one file, and this module turns it into drafts for the owner.

ChatGPT leads the news (owner, 29 Dec 2026). It delivers `news/YYYY-MM-DD.yaml` on the `news` branch; see
`docs/news-desk.md`. Loading a file only creates drafts: nothing here can approve or publish. Every story goes
through the same automatic checks as before, and the text is treated as data.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import freshness, taxonomy
from .checks import has_failures, run_checks
from .db import audit
from .models import Brief, Item, Source

FILE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}\.yaml$")
MAX_BYTES, MAX_STORIES = 200_000, 20
TEXTS = {"headline": 160, "summary": 700, "facts": 1500, "who_says_what": 1200, "analysis": 1500, "notes": 6000}
KNOWN = {*TEXTS, "sectors", "countries", "stage", "deadline", "deadline_note", "source", "more_sources"}
AUTHOR = "ChatGPT"


@dataclass
class LoadResult:
    loaded: list[tuple[int, str, list[str]]] = field(default_factory=list)  # draft number, headline, warnings
    refused: list[tuple[str, str]] = field(default_factory=list)            # headline, reason


def latest_file(folder: Path) -> Path | None:
    files = sorted(p for p in folder.glob("*.yaml") if FILE_NAME.match(p.name)) if folder.is_dir() else []
    return files[-1] if files else None


def _when(value) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    raise ValueError("source.published must be a date, such as 2026-12-29")


def _source(entry, name: str) -> dict:
    if not isinstance(entry, dict):
        raise ValueError(f"{name} needs publisher, title and url")
    out = {k: str(entry.get(k) or "").strip() for k in ("publisher", "title", "url")}
    if not all(out.values()):
        raise ValueError(f"{name} needs publisher, title and url")
    if not out["url"].startswith("https://") or len(out["url"]) > 1000 or re.search(r"\s", out["url"]):
        raise ValueError(f"{name} needs a full https link")
    return out


def _read(entry) -> dict:
    """Check one story's shape. Raises ValueError with a reason a writer can act on."""
    if not isinstance(entry, dict):
        raise ValueError("each story must be a list of named fields")
    if extra := sorted(str(k) for k in set(entry) - KNOWN):
        raise ValueError(f"unknown field: {', '.join(extra)}")
    text = {k: " ".join(str(entry.get(k) or "").split()) for k in TEXTS}
    if missing := [k for k in ("headline", "summary", "facts", "analysis", "notes") if not text[k]]:
        raise ValueError(f"missing: {', '.join(missing)}")
    if long := [f"{k} (over {n} characters)" for k, n in TEXTS.items() if len(text[k]) > n]:
        raise ValueError(f"too long: {', '.join(long)}")
    sectors, countries = entry.get("sectors") or [], entry.get("countries") or []
    if not isinstance(sectors, list) or not sectors or (bad := [s for s in sectors if s not in taxonomy.SECTORS]):
        raise ValueError(f"sectors must be a list from: {', '.join(taxonomy.SECTORS)}")
    if not isinstance(countries, list) or any(not isinstance(c, str) for c in countries):
        raise ValueError("countries must be a list of names, or empty for a world story")
    if unknown := [c for c in countries if c not in taxonomy.COUNTRIES]:
        raise ValueError(f"not an African country name we use: {', '.join(unknown)}")
    stage = str(entry.get("stage") or "")
    if stage and stage not in taxonomy.STAGES:
        raise ValueError(f"stage must be one of: {', '.join(taxonomy.STAGES)}")
    deadline = entry.get("deadline")
    if deadline is not None and (not isinstance(deadline, date) or isinstance(deadline, datetime)):
        raise ValueError("deadline must be a date, such as 2027-01-31")
    source = _source(entry.get("source"), "source")
    more = [_source(s, "each of more_sources") for s in entry.get("more_sources") or []]
    return {**text, "sectors": sectors, "countries": countries, "stage": stage, "deadline": deadline,
            "deadline_note": " ".join(str(entry.get("deadline_note") or "").split())[:200],
            "published": _when(entry["source"].get("published")), "sources": [source, *more]}


def _desk(session: Session) -> Source:
    desk = session.scalar(select(Source).where(Source.key == "news-desk"))
    if desk is None:
        desk = Source(key="news-desk", name="News desk", url="https://eaiag.com", kind="offline", family="media", publisher="",
                      permitted_use="Stories written by the news desk from pages it has read: facts in EAIAG's own words, with "
                                    "credit and a link. Never collected automatically.", active=False, last_error="")
        session.add(desk)
        session.flush()
    return desk


def _save(session: Session, data: dict, position: int, now: datetime) -> Brief:
    main = data["sources"][0]
    item = session.scalar(select(Item).where(Item.url == main["url"]))
    brief = session.scalar(select(Brief).where(Brief.item_id == item.id).order_by(Brief.id.desc())) if item else None
    if brief and brief.status == "published":
        raise ValueError(f"already published as story {brief.id}; ask for a correction instead")
    if brief and brief.contributor_id:
        raise ValueError(f"story {brief.id} belongs to a registered contributor")
    if why := freshness.problem(data["published"], data["deadline"], now):
        raise ValueError(why)
    if item is None:
        item = Item(source_id=_desk(session).id, url=main["url"], title=main["title"], summary="", collected_at=now,
                    content_hash=hashlib.sha256(main["url"].encode()).hexdigest(), sectors=[], countries=[], region="", score=0.0,
                    status="drafted")
        session.add(item)
    item.title, item.summary, item.published_at, item.status = main["title"], data["notes"], data["published"], "drafted"
    item.sectors, item.countries = data["sectors"], data["countries"]
    session.flush()
    if brief is None:
        brief = Brief(item_id=item.id, headline="", summary="", created_at=now)
        session.add(brief)
    brief.item = item
    brief.headline, brief.summary, brief.reported_fact = data["headline"], data["summary"], data["facts"]
    brief.claim, brief.analysis = data["who_says_what"], data["analysis"]
    brief.sectors, brief.countries, brief.sources = data["sectors"], data["countries"], data["sources"]
    brief.stage, brief.deadline, brief.deadline_note = data["stage"], data["deadline"], data["deadline_note"]
    words = " ".join([data["headline"], data["summary"], data["facts"], data["who_says_what"], data["analysis"], main["title"], data["notes"]])
    brief.region = taxonomy.region_for(data["countries"], words) if data["countries"] else taxonomy.GLOBAL
    brief.position, brief.label, brief.ai_model = position, "reported", AUTHOR
    # New wording always needs a new approval and a new sign-off, whatever the story had before.
    brief.status, brief.approved_by, brief.approved_at, brief.specialist_signed_by = "pending", "", None, ""
    brief.editor_note = "Written by the news desk (ChatGPT)."
    brief.needs_specialist = taxonomy.needs_specialist(data["sectors"], words)
    brief.checks = run_checks(brief, f"{main['title']} {data['notes']}")
    session.flush()
    return brief


def load_file(session: Session, path: Path, now: datetime | None = None) -> LoadResult:
    """Load one edition file as drafts, in the file's order. One bad story does not stop the others."""
    now, result = now or datetime.now(timezone.utc), LoadResult()
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is larger than {MAX_BYTES // 1000} KB")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (yaml.YAMLError, UnicodeDecodeError) as exc:
        raise ValueError(f"{path.name} is not valid YAML: {exc}") from exc
    stories = data.get("stories") if isinstance(data, dict) else None
    if not isinstance(stories, list) or not 1 <= len(stories) <= MAX_STORIES:
        raise ValueError(f"{path.name} needs a list called stories, with 1 to {MAX_STORIES} stories")
    seen: set[str] = set()
    for n, entry in enumerate(stories, 1):
        name = str(entry.get("headline") or f"story {n}") if isinstance(entry, dict) else f"story {n}"
        try:
            read = _read(entry)
            if read["sources"][0]["url"] in seen:
                raise ValueError("two stories use the same main source")
            seen.add(read["sources"][0]["url"])
            with session.begin_nested():
                brief = _save(session, read, n, now)
        except (ValueError, TypeError, AttributeError) as exc:
            result.refused.append((name[:160], str(exc)))
            continue
        problems = [c["text"] for c in brief.checks if c["result"] != "pass"]
        if has_failures(brief.checks):
            problems.append("cannot be approved until this is fixed")
        result.loaded.append((brief.id, brief.headline, problems))
    audit(session, AUTHOR, "load_news", f"{path.name}: drafts {[i for i, _, _ in result.loaded]}, refused {len(result.refused)}")
    return result


def report(result: LoadResult, name: str) -> str:
    lines = [f"# News desk: {name}", "", f"{len(result.loaded)} loaded for the owner to read, {len(result.refused)} refused.", ""]
    lines += [f"- {i}: {h}" + (f" ({'; '.join(p)})" if p else "") for i, h, p in result.loaded]
    lines += [f"- REFUSED: {h}: {why}" for h, why in result.refused]
    return "\n".join(lines) + "\n"
