"""What the morning still owes: GitHub starts timed jobs late, or not at all (30 Dec 2026: the 07:00 edition never started).

`.github/workflows/morning.yml` asks this several times each morning and starts the missing job. It never
approves anything: an edition is due only when the owner has already approved stories.
"""

from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Brief, Edition, Short

EAT = ZoneInfo("Africa/Nairobi")
EDITION = (time(7, 0), time(12, 0))   # after midday, stories the owner approves wait for the next morning
SHORTS = (time(7, 30), time(18, 0))


def due(session: Session, now: datetime | None = None) -> str:
    """The pipeline step to start now: "publish", "shorts" or "" when nothing is missing."""
    local = (now or datetime.now(timezone.utc)).astimezone(EAT)
    day, at = local.date().isoformat(), local.time()
    if session.scalar(select(Edition.id).where(Edition.slug.like(f"{day}-%")).limit(1)) is None:
        waiting = session.scalar(select(Brief.id).where(Brief.status == "approved").limit(1))
        return "publish" if waiting is not None and EDITION[0] <= at < EDITION[1] else ""
    made = session.scalar(select(Short.id).where(Short.key.like(f"{day}-%")).limit(1))
    return "shorts" if made is None and SHORTS[0] <= at < SHORTS[1] else ""
