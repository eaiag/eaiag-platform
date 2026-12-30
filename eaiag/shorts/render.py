"""Render EAIAG Shorts on our own machine with free tools: Pillow draws the frames, ffmpeg encodes.

No paid video service. Every word comes from a published brief. The picture is a registered library
photo that matches the story's sector (eaiag/photos.yaml), or the moving map of Africa when none does.
Colours and fonts are the website's.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image, ImageDraw, ImageFont

from .. import photos, taxonomy
from .plan import ASPECTS, Scene, ShortPlan

# The website's own colours (V2 design), plus one deeper charcoal so the red reads clearly on dark scenes.
RED, INK, BODY, BAND, WHITE = (245, 16, 34), (48, 52, 58), (70, 76, 84), (244, 246, 247), (255, 255, 255)
DEEP = (27, 30, 34)
HANDLE = "@eaiag1"
FPS = 24
INTRO_FRAMES = 12  # half a second: the red wipe and the text sliding up

# Same coarse outline and hubs as the home page hero (eaiag/static/motion.js).
AFRICA = [(-17.1, 21), (-13, 27.5), (-9.8, 30), (-6, 35.8), (10, 37.2), (11.5, 33), (20, 32), (25, 31.6), (32.3, 31.3),
          (34.5, 28), (37.5, 22), (39, 16), (43.3, 12.5), (51.2, 11.8), (51, 10.5), (44, 1), (40.5, -2.5), (39.3, -7.5),
          (40.5, -11), (40.8, -15), (35.3, -22), (32.9, -26), (30, -31), (25.5, -34), (20, -34.8), (18.3, -31.8),
          (15, -27), (11.8, -17.5), (13.5, -11), (12, -5), (9.5, -1), (9.5, 3.5), (8, 4.5), (4.5, 6.3), (-2, 4.7),
          (-7.5, 4.4), (-12.5, 7.5), (-15, 10.9), (-17.1, 14.7), (-16.5, 19.5)]
MADAGASCAR = [(49.3, -12), (50.5, -15.5), (47.2, -25), (44, -24.5), (43.3, -21.5), (44.4, -16.2)]
# Capital cities, as (longitude, latitude), except where the commercial centre is better known on a business map.
HUBS = {
    "Uganda": (32.58, 0.35), "Kenya": (36.82, -1.29), "Rwanda": (30.06, -1.95), "Tanzania": (39.28, -6.79), "Burundi": (29.36, -3.38),
    "South Sudan": (31.58, 4.85), "Ethiopia": (38.75, 9.03), "Somalia": (45.32, 2.05), "Djibouti": (43.15, 11.59), "Eritrea": (38.93, 15.32),
    "Sudan": (32.56, 15.5), "Nigeria": (3.38, 6.52), "Ghana": (-0.19, 5.6), "Senegal": (-17.45, 14.69), "Côte d'Ivoire": (-4.01, 5.35),
    "Ivory Coast": (-4.01, 5.35), "Benin": (2.42, 6.37), "Togo": (1.22, 6.13), "Mali": (-8.0, 12.64), "Burkina Faso": (-1.52, 12.37),
    "Niger": (2.11, 13.51), "Guinea": (-13.68, 9.54), "Sierra Leone": (-13.23, 8.48), "Liberia": (-10.8, 6.3), "Gambia": (-16.58, 13.45),
    "Mauritania": (-15.98, 18.08), "Cameroon": (9.7, 4.05), "Gabon": (9.45, 0.39), "Chad": (15.04, 12.13), "DR Congo": (15.27, -4.44),
    "Equatorial Guinea": (8.78, 3.75), "Central African Republic": (18.56, 4.36), "Angola": (13.23, -8.84), "Zambia": (28.32, -15.39),
    "Zimbabwe": (31.05, -17.83), "Malawi": (33.79, -13.97), "Mozambique": (32.57, -25.97), "Botswana": (25.91, -24.65),
    "Namibia": (17.08, -22.56), "South Africa": (28.05, -26.2), "Lesotho": (27.48, -29.31), "Eswatini": (31.13, -26.31),
    "Madagascar": (47.51, -18.88), "Egypt": (31.24, 30.04), "Libya": (13.19, 32.89), "Tunisia": (10.17, 36.81), "Algeria": (3.06, 36.75),
    "Morocco": (-7.59, 33.57),
}


def _inside(poly, x, y) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside
FONTS = Path(__file__).parent / "fonts"
SERIF, BOLD = "SourceSerif4-Semibold.otf", "InterDisplay-Bold.otf"
CHANNELS = ["youtube", "tiktok", "instagram", "facebook", "linkedin", "x", "whatsapp"]


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / name), size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def _balance(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    """Even line lengths for headlines, so a single word is not left alone on the last line."""
    lines = _wrap(draw, text, font, width)
    narrow = width
    while narrow > width * 0.55:
        narrow = int(narrow * 0.97)
        trial = _wrap(draw, text, font, narrow)
        if len(trial) > len(lines) or any(draw.textlength(x, font=font) > width for x in trial):
            break
        lines = trial
    return lines


def _ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def brief_link(site_url: str, brief_id: int, channel: str, campaign: str) -> str:
    query = urlencode({"utm_source": channel, "utm_medium": "social", "utm_campaign": campaign})
    return f"{site_url.rstrip('/')}/brief/{brief_id}.html?{query}"


def _qr(url: str, size: int) -> Image.Image:
    import segno
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=10, border=2, dark="#30343a")
    return Image.open(buf).convert("RGB").resize((size, size), Image.NEAREST)


# The first amount in a sentence that is worth showing large: money, a percentage, or a number with its unit.
_FIGURE = re.compile(
    r"(?:US\$|[$€£₦]|GH₵|(?:\b(?:USD|EUR|GBP|CAD|AUD|INR|CNY|JPY|ZAR|NGN|GHS|EGP|MAD|KES|UGX|TZS|RWF|[KTU]?Sh)) ?)"
    r"\d[\d,.]*\d?(?: ?(?:million|billion|trillion|bn|m))?\b"
    # Never the tail of a longer number or of an amount in another currency: "KSh2.1 billion" is not "1 billion".
    r"|(?<![\w.,$€£₦₵])\d[\d,.]*(?:%| per ?cent\b)"
    r"|(?<![\w.,$€£₦₵])\d[\d,.]*[ -](?:million|billion|trillion|GW|MW|km|tonnes|tons|barrels|jobs|countries|days?|months?|years?)\b(?!-)")


def figure_in(text: str) -> str:
    """The one figure in a sentence, copied exactly as the brief writes it.

    A sentence with two or more ("from 8 GW to 10 GW") gets none: picking one could mislead.
    """
    found = {m.group(0) for m in _FIGURE.finditer(text)}
    return found.pop() if len(found) == 1 else ""


def source_line(brief) -> str:
    source = next((s for s in brief.sources or [] if s.get("publisher")), None)
    if not source:
        return ""
    when = brief.item.published_at if brief.item else None
    return f"Source: {source['publisher']}" + (f", {when.day} {when:%B %Y}" if when else "")


class Painter:
    """Draws one short at one size: a picture area and a text area that never overlap."""

    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.u = min(w, h) / 1080  # one unit at 1080 px on the short side
        self.pad = int(72 * self.u)
        self.wide = w > h * 1.3
        if self.wide:            # 16:9: picture on the right
            self.pic = (int(w * 0.56), 0, w, h)
            self.text = (self.pad, int(170 * self.u), int(w * 0.53), h - int(170 * self.u))
        else:                    # picture on top; phones cover the bottom of a 9:16 video, so it stays clear
            split = 0.44 if h > w * 1.6 else 0.40 if h > w else 0.36
            foot = int((470 if h > w * 1.6 else 178) * self.u)
            self.pic = (0, 0, w, int(h * split))
            self.text = (self.pad, int(h * split) + int(34 * self.u), w - self.pad, h - foot)
        self._cache: dict = {}
        self._fonts: dict = {}

    def f(self, name: str, px: float):
        key = (name, max(12, int(px * self.u)))
        if key not in self._fonts:
            self._fonts[key] = _font(*key)
        return self._fonts[key]

    def fit(self, d, text: str, name: str, largest: int, smallest: int, width: int, height: int, leading: float):
        """The largest size at which the text fits its space."""
        for px in range(largest, smallest - 1, -2):
            font = self.f(name, px)
            lines = _wrap(d, text, font, width)
            step = int(px * leading * self.u)
            if (len(lines) - 1) * step + int(px * 1.36 * self.u) <= height and all(d.textlength(x, font=font) <= width for x in lines):
                break
        if name == SERIF:
            lines = _balance(d, text, font, width)
        return font, lines, step

    def _shade(self, pic: Image.Image, ground, top: bool) -> None:
        """Fades the picture into the text area and, on photos, darkens the top so the brand always reads."""
        w, h = pic.size
        if "fade" not in self._cache:
            depth = int((w if self.wide else h) * 0.30)
            fade = Image.new("L", (depth, h) if self.wide else (w, depth))
            d = ImageDraw.Draw(fade)
            for i in range(depth):
                a = int(255 * (1 - i / depth) ** 1.6)
                d.line([(i, 0), (i, h)] if self.wide else [(0, depth - 1 - i), (w, depth - 1 - i)], fill=a)
            dark = Image.new("L", (w, int(h * 0.35)))
            d = ImageDraw.Draw(dark)
            for y in range(dark.height):
                d.line([(0, y), (w, y)], fill=int(150 * (1 - y / dark.height)))
            self._cache["fade"], self._cache["dark"] = fade, dark
        fade, dark = self._cache["fade"], self._cache["dark"]
        if top:
            pic.paste(DEEP, (0, 0), dark)
        pic.paste(ground, (0, 0) if self.wide else (0, h - fade.height), fade)

    def _photo(self, photo: photos.Photo, zoom: float) -> Image.Image:
        x0, y0, x1, y1 = self.pic
        w, h = x1 - x0, y1 - y0
        key = ("photo", photo.file)
        if key not in self._cache:
            with Image.open(photos.FOLDER / photo.file) as im:
                self._cache[key] = im.convert("RGB")
        im = self._cache[key]
        scale = min(im.width / w, im.height / h) / (1 + 0.10 * zoom)
        cw, ch = min(im.width, w * scale), min(im.height, h * scale)  # rounding must never step outside the photo
        left, top = (im.width - cw) * (0.42 + 0.16 * zoom), (im.height - ch) / 2
        return im.resize((w, h), Image.BILINEAR, box=(left, top, min(im.width, left + cw), min(im.height, top + ch)))

    def _map(self, brief, clock: float, ground) -> Image.Image:
        """The dotted map of Africa: a slow wave of light, and a labelled pulse on the story's own countries."""
        x0, y0, x1, y1 = self.pic
        w, h = x1 - x0, y1 - y0
        clear = 0 if self.wide else int(132 * self.u)  # below the brand
        side = int(min(w * 0.94, h - clear - 10 * self.u))
        ox = (w - side) // 2 if self.wide else w - side - int(20 * self.u)
        oy = (h - side) // 2 if self.wide else clear
        light = ground == WHITE
        still, lit = ((203, 208, 213), INK) if light else ((84, 90, 98), (200, 204, 209))

        def at(lon: float, lat: float) -> tuple[float, float]:
            return ox + (lon + 18) / 72 * side, oy + (38 - lat) / 74 * side

        if "dots" not in self._cache:
            self._cache["dots"] = [(lon, at(lon, lat)) for lat in (37 - 1.7 * i for i in range(43)) for lon in (-17.5 + 1.7 * i for i in range(41))
                                   if _inside(AFRICA, lon, lat) or _inside(MADAGASCAR, lon, lat)]
        img = Image.new("RGB", (w, h), ground)
        d = ImageDraw.Draw(img)
        r = max(1.5, side * 0.0068)
        front = -30 + (clock * 14) % 110
        for lon, (x, y) in self._cache["dots"]:
            glow = max(0.0, 1 - abs(lon - front) / 14)
            d.ellipse([x - r, y - r, x + r, y + r], fill=tuple(int(a + (b - a) * glow) for a, b in zip(still, lit)))
        font = self.f("Inter-SemiBold.otf", 32)
        for i, name in enumerate(c for c in dict.fromkeys(brief.countries or []) if c in HUBS):
            x, y = at(*HUBS[name])
            phase = (clock * 0.7 + i * 0.4) % 1.0
            ring = (12 + 46 * phase) * self.u
            d.ellipse([x - ring, y - ring, x + ring, y + ring], outline=tuple(int(a + (b - a) * phase) for a, b in zip(RED, ground)),
                      width=max(2, int(4 * self.u)))
            core = 12 * self.u
            d.ellipse([x - core, y - core, x + core, y + core], fill=RED)
            d.text((x + 26 * self.u, y), name, font=font, fill=INK if light else WHITE, anchor="lm", stroke_width=max(2, int(6 * self.u)), stroke_fill=ground)
        return img

    def _page(self, plan: ShortPlan, scene: Scene, index: int, photo, qr) -> tuple[Image.Image, Image.Image]:
        """Everything that keeps still in a scene: the ground with its footer, and the text to slide in."""
        key = ("page", index)
        if key in self._cache:
            return self._cache[key]
        u, (x0, y0, x1, y1) = self.u, self.text
        width, room = x1 - x0, y1 - y0
        dark = scene.kind == "title" or (scene.kind == "point" and index % 2 == 0)
        ground, strong, soft = (DEEP, WHITE, (205, 209, 214)) if dark else (WHITE, INK, BODY)
        brief = plan.briefs[scene.brief]
        page = Image.new("RGB", (self.w, self.h), ground)
        d = ImageDraw.Draw(page)
        # Footer: trust label, source and photo credit, always visible.
        lf = self.f("Inter-SemiBold.otf", 26)
        fy = y1 + int(34 * u)
        label = taxonomy.LABELS[brief.label or "reported"][0]
        lw = d.textlength(label, font=lf) + 32 * u
        d.rectangle([x0, fy, x0 + lw, fy + int(46 * u)], outline=strong, width=max(2, int(2 * u)))
        d.text((x0 + 16 * u, fy + 23 * u), label, font=lf, fill=strong, anchor="lm")
        def one_line(text: str, x: float, y: float, largest: int) -> None:
            for px in range(largest, 15, -1):
                font = self.f("Inter-Regular.otf", px)
                if d.textlength(text, font=font) <= x1 - x:
                    break
            d.text((x, y), text, font=font, fill=soft, anchor="lm")

        one_line(source_line(brief) if scene.kind != "end" else "Every story links to its publisher", x0 + lw + 22 * u, fy + 23 * u, 27)
        if photo:
            one_line(f"Library photo: {photo.shows}. {photo.credit}", x0, fy + 74 * u, 23)
        # The words.
        words = Image.new("RGB", (width, room), ground)
        d = ImageDraw.Draw(words)
        top = 0
        if scene.kind == "title":
            if scene.sub:
                d.rectangle([0, 14 * u, 34 * u, 20 * u], fill=RED)
                d.text((50 * u, 17 * u), scene.sub, font=self.f("Inter-SemiBold.otf", 32), fill=soft, anchor="lm")
                top = int(62 * u)
            font, rows, step = self.fit(d, scene.text, SERIF, 104, 40, width, room - top, 1.12)
            for i, row in enumerate(rows):
                d.text((0, top + i * step), row, font=font, fill=RED if i == len(rows) - 1 and len(rows) > 1 else strong)
        elif scene.kind == "point":
            figure = figure_in(scene.text)
            if figure:
                big, _, _ = self.fit(d, figure, BOLD, 170 if not self.wide else 150, 60, width, int(room * 0.42), 1.0)
                d.text((-2 * u, 0), figure, font=big, fill=RED)
                top = int(d.textbbox((0, 0), figure, font=big)[3] + 34 * u)
            else:
                d.rectangle([0, 6 * u, 80 * u, 14 * u], fill=RED)
                top = int(48 * u)
            font, rows, step = self.fit(d, scene.text, "Inter-SemiBold.otf", 68, 28, width, room - top, 1.32)
            for i, row in enumerate(rows):
                d.text((0, top + i * step), row, font=font, fill=strong)
        elif scene.kind == "deadline":
            d.rectangle([0, 14 * u, 34 * u, 20 * u], fill=RED)
            d.text((50 * u, 17 * u), "Opportunity", font=self.f("Inter-SemiBold.otf", 32), fill=soft, anchor="lm")
            top = int(62 * u)
            font, rows, step = self.fit(d, scene.text, SERIF, 116, 48, width, int(room * 0.55), 1.1)
            for i, row in enumerate(rows):
                d.text((0, top + i * step), row, font=font, fill=RED)
            top += len(rows) * step + int(26 * u)
            font, rows, step = self.fit(d, scene.sub, "Inter-Regular.otf", 44, 26, width, room - top, 1.35)
            for i, row in enumerate(rows):
                d.text((0, top + i * step), row, font=font, fill=soft)
        else:  # end card: the words on the left, the QR code beside them
            side = qr.size[0] if qr is not None else 0
            w2 = width - side - int(40 * u) if side else width
            font, rows, step = self.fit(d, scene.text, SERIF, 76, 34, w2, int(room * 0.55), 1.14)
            for i, row in enumerate(rows):
                d.text((0, i * step), row, font=font, fill=strong)
            top = len(rows) * step + int(26 * u)
            font, rows, step = self.fit(d, scene.sub, "Inter-Regular.otf", 36, 20, w2, room - top - int(66 * u), 1.35)
            for i, row in enumerate(rows):
                d.text((0, top + i * step), row, font=font, fill=soft)
            top += len(rows) * step + int(18 * u)
            d.text((0, top), f"Follow {HANDLE}", font=self.f("Inter-SemiBold.otf", 36), fill=RED)
            if side:
                words.paste(qr, (width - side, 0))
        self._cache[key] = (page, words)
        return page, words

    def frame(self, plan: ShortPlan, scene: Scene, index: int, total: int, t: float, qr: Image.Image | None,
              clock: float = 0.0, progress: float | None = None, photo: photos.Photo | None = None) -> Image.Image:
        u = self.u
        page, words = self._page(plan, scene, index, photo, qr)
        img = page.copy()
        ground = page.getpixel((0, self.h - 1))
        x0, y0, x1, y1 = self.text
        px0, py0, px1, py1 = self.pic
        e = _ease(t)
        # Picture.
        pic = self._photo(photo, min(1.0, clock / 60)) if photo else self._map(plan.briefs[scene.brief], clock, ground)
        if photo:
            self._shade(pic, ground, top=not self.wide)
        img.paste(pic, (px0, py0))
        # Words slide up as the scene starts, inside their own area.
        shift = int((1 - e) * 70 * u)
        if shift:
            words = words.crop((0, 0, words.width, words.height - shift))
        img.paste(words, (x0, y0 + shift))
        d = ImageDraw.Draw(img)
        if t < 1:  # a red wipe clears from left to right
            right = px0 if self.wide else self.w
            d.rectangle([int(right * e), 0 if self.wide else y0 - int(34 * u), right, self.h], fill=RED)
        # Brand and segment.
        by, bh = int(56 * u), int(62 * u)
        bf, sf = self.f(BOLD, 40), self.f("Inter-SemiBold.otf", 30)
        bw = d.textlength("EAIAG", font=bf) + 36 * u
        d.rectangle([self.pad, by, self.pad + bw, by + bh], fill=RED)
        d.text((self.pad + 18 * u, by + bh / 2), "EAIAG", font=bf, fill=WHITE, anchor="lm")
        on_ground = ground == WHITE and (self.wide or photo is None)
        d.text((self.pad + bw + 24 * u, by + bh / 2), "Briefs", font=sf, fill=INK if on_ground else WHITE, anchor="lm")
        # Progress, one tick per scene.
        gap, ty = int(8 * u), y1 + int(136 * u)
        tick = (x1 - x0 - gap * (total - 1)) / total
        idle = (222, 226, 229) if ground == WHITE else (78, 84, 92)
        for i in range(total):
            left = x0 + i * (tick + gap)
            d.rectangle([left, ty, left + tick, ty + int(6 * u)], fill=RED if i < index else idle)
            if i == index and (progress is None or progress > 0):
                d.rectangle([left, ty, left + tick * (1.0 if progress is None else progress), ty + int(6 * u)], fill=RED)
        return img


SERIES = "EAIAG Briefs"  # what readers see on every video and post (owner, 29 Dec 2026); segments name the daily slots only


def scene_photos(plan: ShortPlan) -> list[photos.Photo | None]:
    """One registered photo per story, matched as on the website (country, headline words, sector) and never used twice; None means the map."""
    library, used, chosen = photos.load(), set(), []
    for brief in plan.briefs:
        photo = photos.pick(library, brief.sectors or [], used, brief.headline, brief.countries or [])
        if photo:
            used.add(photo.file)
        chosen.append(photo)
    return chosen


def _encoder(w: int, h: int, out: Path, sound: Path | None = None) -> subprocess.Popen:
    # Speech at the usual loudness for social video, so it is as loud as the videos around it.
    audio = ["-i", str(sound), "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", "-c:a", "aac", "-b:a", "128k", "-ar", "48000"] if sound else ["-an"]
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", *audio[:2 if sound else 0],
           "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-movflags", "+faststart", *audio[2 if sound else 0:], str(out)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


def _srt(scenes: list[Scene]) -> str:
    def stamp(s: float) -> str:
        ms = int(round(s * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"
    out, t = [], 0.0
    for i, s in enumerate(scenes, 1):
        text = s.text if s.kind in ("point", "end") else f"{s.text}\n{s.sub}".strip()
        out.append(f"{i}\n{stamp(t)} --> {stamp(t + s.seconds)}\n{text}\n")
        t += s.seconds
    return "\n".join(out)


def post_text(plan: ShortPlan, channel: str, site_url: str) -> str:
    """The caption for one channel: EAIAG's summary in 50 to 100 words, links and attribution."""
    from .plan import sentences
    lead = plan.briefs[0]
    words: list[str] = []
    for b in plan.briefs:
        for s in [b.headline + "."] + sentences(b.summary):
            if len(words) + len(s.split()) > 100:
                break
            words += s.split()
    body = " ".join(words)
    tags = ["#Africa", "#Business", "#EAIAG"]
    tags += ["#" + "".join(p.title() for p in taxonomy.sector_label(s).replace("and", " ").split()) for s in lead.sectors[:1]]
    tags += ["#" + c.replace(" ", "").replace("'", "") for c in lead.countries[:2]]
    link = brief_link(site_url, lead.id, channel, f"short-{plan.key}")
    label = "Reported. Summary by EAIAG. Read the full story on eaiag.com."
    if channel == "x":  # 280 characters: headline, link and label only
        short = lead.headline if len(lead.headline) <= 136 else lead.headline[:133] + "…"
        return f"{SERIES}: {short}\n{link}\nReported. Full story on EAIAG.\n{' '.join(tags[:3])}"
    parts = [f"{SERIES}: {body}", f"Read more: {link}",
             f"Free newsletter, Tuesdays and Fridays: {site_url.rstrip('/')}/newsletter"]
    parts += [label, " ".join(tags)]
    return "\n\n".join(parts)


def render_plan(plan: ShortPlan, out_root: Path, site_url: str, aspects: list[str] | None = None,
                carousel: bool = True, narrator=None) -> dict:
    """Render one short: a video per aspect ratio, captions, carousel, per-channel captions and a manifest."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed. It is free: https://ffmpeg.org/download.html")
    out = out_root / plan.key
    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}
    lead = plan.briefs[0]
    qr_link = brief_link(site_url, lead.id, "qr", f"short-{plan.key}")
    pictures = scene_photos(plan)
    sound = None
    if narrator is not None:  # the words set the pace: each scene lasts as long as they take to say
        sound = out / "voice.wav"
        narrator.narrate(plan, sound)
    for aspect in aspects or list(ASPECTS):
        w, h = ASPECTS[aspect]
        painter = Painter(w, h)
        qr = _qr(qr_link, int(300 * painter.u))
        target = out / f"video-{aspect}.mp4"
        encoder = _encoder(w, h, target, sound)
        clock, shown = 0.0, 0
        try:
            for i, scene in enumerate(plan.scenes):
                last = round((clock + scene.seconds) * FPS)  # whole frames, so the length stays exact
                count = last - shown
                for f in range(count):
                    frame = painter.frame(plan, scene, i, len(plan.scenes), (f + 1) / INTRO_FRAMES, qr if scene.kind == "end" else None,
                                          clock=shown / FPS, progress=(f + 1) / count, photo=pictures[scene.brief])
                    encoder.stdin.write(frame.tobytes())
                    shown += 1
                clock += scene.seconds
        finally:
            encoder.stdin.close()
            failed = encoder.wait()
        if failed:
            raise RuntimeError(f"ffmpeg could not make {target.name}")
        files[f"video_{aspect}"] = f"video-{aspect}.mp4"
    if sound:
        sound.unlink()  # it is inside the videos now
    (out / "captions.srt").write_text(_srt(plan.scenes), encoding="utf-8")
    files["captions"] = "captions.srt"
    (out / "voiceover-script.txt").write_text(
        "\n".join(f"[{s.seconds:.1f}s] {s.text}" + (f" — {s.sub}" if s.sub and s.kind != "title" else "") for s in plan.scenes),
        encoding="utf-8")
    files["voiceover_script"] = "voiceover-script.txt"
    if carousel:
        painter = Painter(1080, 1350)
        qr = _qr(qr_link, int(300 * painter.u))
        slides = plan.scenes[:8]
        for i, scene in enumerate(slides):
            painter.frame(plan, scene, i, len(slides), 1.0, qr if scene.kind == "end" else None, photo=pictures[scene.brief]) \
                .save(out / f"carousel-{i + 1}.png")
        files["carousel"] = [f"carousel-{i + 1}.png" for i in range(len(slides))]
    for channel in CHANNELS:
        (out / f"post-{channel}.txt").write_text(post_text(plan, channel, site_url), encoding="utf-8")
    files["posts"] = [f"post-{c}.txt" for c in CHANNELS]
    manifest = {
        "key": plan.key, "segment": plan.slot.segment, "format": plan.slot.fmt,
        "post_at_eat": f"{plan.day.isoformat()} {plan.slot.at.strftime('%H:%M')}",
        "briefs": [b.id for b in plan.briefs], "seconds": sum(s.seconds for s in plan.scenes),
        "links": {"eaiag": brief_link(site_url, lead.id, "short", f"short-{plan.key}"),
                  "sources": [s.get("url") for s in lead.sources or [] if str(s.get("url", "")).startswith(("http://", "https://"))]},
        "label": "Reported", "voice": narrator.voice if narrator else "", "files": files,
        "posting": "off until an editor approves this short and the owner switches posting on",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
