"""Step 7: write the dashboard, one self-contained HTML file that opens offline.

Fonts and the image-export library are inlined, so the file needs no internet.
"""
from __future__ import annotations

import base64
import json
from pathlib import Path

from .common import Paths, say

ASSETS = Path(__file__).parent / "assets"


def _fonts() -> str:
    def face(family, file, weight):
        b64 = base64.b64encode((ASSETS / "fonts" / file).read_bytes()).decode()
        return f"@font-face{{font-family:'{family}';src:url(data:font/woff2;base64,{b64}) format('woff2');font-weight:{weight};font-display:swap}}"
    return "\n".join([face("Bricolage Grotesque", "bricolage.woff2", "200 800"),
                      face("DM Mono", "dmmono-400.woff2", "400"), face("DM Mono", "dmmono-500.woff2", "500")])


def run(paths: Paths, data: dict, demo: bool = False) -> Path:
    html = (ASSETS / "template.html").read_text()
    shot = (ASSETS / "modern-screenshot.js").read_text().replace("</script>", "<\\/script>")
    blob = json.dumps(data, ensure_ascii=False, default=str).replace("</", "<\\/")
    html = html.replace("__FONTS__", _fonts()).replace("__SCREENSHOT__", shot).replace("__DATA__", blob)
    paths.dashboard.write_text(html, encoding="utf-8")
    say(f"Wrote the dashboard ({len(html) // 1024:,} KB, works offline)")
    return paths.dashboard
