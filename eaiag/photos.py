"""The photo register: only pictures with a recorded licence can appear on the site.

Every picture sits in `eaiag/static/photos/` and has an entry in `eaiag/photos.yaml` saying where it came
from and what allows EAIAG to use it. A picture without an entry, or an entry without its licence details,
stops the build, so an unlicensed photo cannot reach readers by accident. With no pictures registered the
pages use their text-only layout.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import taxonomy

REGISTER = Path(__file__).parent / "photos.yaml"
FOLDER = Path(__file__).parent / "static" / "photos"
REQUIRED = ("file", "alt", "shows", "credit", "licence", "source_url", "checked", "width", "height", "sectors")
# Licences that allow use on a site that carries advertising. Non-commercial licences are left out on purpose.
LICENCES = {"Unsplash License", "Pexels License", "Pixabay Content License", "CC0", "Public domain", "CC BY 2.0", "CC BY 3.0",
            "CC BY 4.0", "Owned by EAIAG", "Written permission"}
SUFFIXES = {".jpg", ".jpeg", ".webp", ".avif", ".png"}


class PhotoError(ValueError):
    pass


@dataclass(frozen=True)
class Photo:
    file: str
    alt: str
    shows: str
    credit: str
    licence: str
    source_url: str
    checked: str
    width: int
    height: int
    sectors: tuple[str, ...] = field(default=())
    words: tuple[str, ...] = field(default=())  # optional: the picture suits stories that use these words
    only_words: bool = False  # optional: use it only for stories that use one of its words (a map, for example)
    country: str = ""  # optional: the place shown; never used for a story about another country

    @property
    def caption(self) -> str:
        """What readers see under the picture. EAIAG's own maps and charts are not library photos."""
        return f"{self.shows}. {self.credit}" if self.licence == "Owned by EAIAG" else f"Library photo: {self.shows}. {self.credit}"


def load(register: Path = REGISTER, folder: Path = FOLDER) -> list[Photo]:
    data = yaml.safe_load(register.read_text(encoding="utf-8")) or {}
    library: list[Photo] = []
    for entry in data.get("photos") or []:
        name = str(entry.get("file", "?"))
        missing = [f for f in REQUIRED if not entry.get(f)]
        if missing:
            raise PhotoError(f"Photo {name} is missing {', '.join(missing)}")
        if Path(name).name != name or Path(name).suffix.lower() not in SUFFIXES:
            raise PhotoError(f"Photo {name} must be a plain picture file name")
        if entry["licence"] not in LICENCES:
            raise PhotoError(f"Photo {name} has licence {entry['licence']!r}, which is not on the allowed list")
        if not str(entry["source_url"]).startswith("https://"):
            raise PhotoError(f"Photo {name} needs an https link to its source page")
        unknown = [s for s in entry["sectors"] if s not in taxonomy.SECTORS]
        if unknown:
            raise PhotoError(f"Photo {name} has unknown sectors {', '.join(unknown)}")
        if not (folder / name).is_file():
            raise PhotoError(f"Photo {name} is registered but the file is not there")
        if name in {p.file for p in library}:
            raise PhotoError(f"Photo {name} is registered twice")
        library.append(Photo(**{f: entry[f] for f in REQUIRED if f not in ("checked", "sectors")},
                             checked=str(entry["checked"]), sectors=tuple(entry["sectors"]),
                             words=tuple(str(w).lower() for w in entry.get("words") or ()),
                             country=str(entry.get("country") or ""), only_words=bool(entry.get("only_words"))))
    known = {p.file for p in library}
    stray = sorted(f.name for f in folder.glob("*") if f.suffix.lower() in SUFFIXES and f.name not in known) if folder.is_dir() else []
    if stray:
        raise PhotoError(f"Not in the photo register: {', '.join(stray)}")
    return library


def pick(library: list[Photo], sectors: list[str], used: set[str] = frozenset(), text: str = "",
         countries: list[str] = ()) -> Photo | None:
    """The best unused picture for the story, or None. Never a picture of an unrelated sector or the wrong country.

    A picture of the story's own country comes first, then one whose `words` appear in the story (so a refinery
    story does not get solar panels), then the closest sector, then one that shows no particular place.
    """
    said = set(re.findall(r"[a-z]+", text.lower()))
    fits = [p for p in library if p.file not in used and set(p.sectors) & set(sectors or [])
            and not (p.only_words and not said & set(p.words))
            and not (p.country and countries and p.country not in countries)]
    if not fits:
        return None
    return max(fits, key=lambda p: (bool(p.country and p.country in countries), bool(said & set(p.words)),
                                    -min(sectors.index(s) for s in p.sectors if s in sectors), not p.country))
