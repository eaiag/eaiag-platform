"""The installable app: the website itself, on the home screen (owner, 27 Dec 2026)."""

import json
import struct

from conftest import NOW
from eaiag.publish import build_site


def _build(session, tmp_path):
    build_site(session, tmp_path, "https://eaiag.example", NOW, public_url="")
    return tmp_path


def test_manifest_icons_and_worker_are_where_phones_look(session, tmp_path):
    site = _build(session, tmp_path)
    manifest = json.loads((site / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["short_name"] == "EAIAG" and manifest["display"] == "standalone" and manifest["start_url"] == "/"
    for icon in manifest["icons"]:
        data = (site / icon["src"].lstrip("/")).read_bytes()
        assert "x".join(map(str, struct.unpack(">II", data[16:24]))) == icon["sizes"]
    assert {i.get("purpose", "any") for i in manifest["icons"]} == {"any", "maskable"}
    assert (site / "sw.js").is_file() and not (site / "static" / "sw.js").exists()
    home = (site / "index.html").read_text(encoding="utf-8")
    assert 'rel="manifest" href="/manifest.webmanifest"' in home and "apple-touch-icon.png" in home
    assert home.count('href="/app.html"') == 2  # phone menu and footer


def test_everything_saved_at_install_exists(session, tmp_path):
    site = _build(session, tmp_path)
    worker = (site / "sw.js").read_text(encoding="utf-8")
    shell = json.loads("[" + worker.split("const SHELL = [")[1].split("]")[0] + "]")
    for path in shell:
        name = "index.html" if path == "/" else path.lstrip("/") if path.startswith("/static/") else path.lstrip("/") + ".html"
        assert (site / name).is_file(), path


def test_app_page_offers_all_three_ways(session, tmp_path):
    page = (_build(session, tmp_path) / "app.html").read_text(encoding="utf-8")
    assert "data-install" in page and "https://wa.me/?text=" in page and "eaiag.example/app" in page
    assert "Add to Home Screen" in page and "Android phones" in page
    page = page[page.index("<main"):]  # the header has its own Share link
    assert page.index("data-install ") < page.index("https://wa.me/?text=") < page.index('class="app-qr"><svg')  # the QR code comes last


def test_install_button_never_leaves_the_reader_with_nothing(session, tmp_path):
    """Owner, 29 Dec 2026: "Download does not work". The page named a button that most browsers never showed."""
    site = _build(session, tmp_path)
    page, script = [(site / f).read_text(encoding="utf-8") for f in ("app.html", "static/site.js")]
    assert "data-install-help" in page and 'id="android"' in page and 'id="iphone"' in page
    assert "else install.hidden = false;" in script and "help.hidden = false;" in script


def test_every_page_and_story_can_be_shared(session, tmp_path):
    """Owner, 29 Dec 2026: "The website does not have a share option"."""
    from test_v2_design import _stories
    from eaiag.publish import build_site
    b = _stories(session, 1)[0]
    build_site(session, tmp_path, "https://eaiag.example")
    for name in ("index.html", "app.html", "world.html"):
        assert "data-share" in (tmp_path / name).read_text(encoding="utf-8")
    page = (tmp_path / f"brief/{b.id}.html").read_text(encoding="utf-8")
    top, rest = page.split("Reported fact</h2>")
    for part in (top[top.index("<main"):], rest):
        for name in ("WhatsApp", "Facebook", ">X<", "LinkedIn", "Copy link"):
            assert name in part


def test_styles_and_script_carry_the_version_of_their_content(session, tmp_path):
    """Returning readers kept yesterday's styles after a design change (found on the live site, 30 Dec 2026)."""
    import hashlib
    import re
    from eaiag.publish import build_site
    build_site(session, tmp_path, "https://eaiag.example", NOW, public_url="")
    page = (tmp_path / "index.html").read_text(encoding="utf-8")
    for name in ("site.css", "v2.css", "site.js"):
        version = re.search(rf'"/static/{re.escape(name)}\?v=([0-9a-f]+)"', page)[1]
        assert hashlib.sha256((tmp_path / "static" / name).read_bytes()).hexdigest().startswith(version)
