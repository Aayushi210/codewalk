"""Puts the guide's content into one HTML file that works offline and can be shared."""
import html
import json
from pathlib import Path

TEMPLATE = Path(__file__).parent / "templates" / "guide.html"


def render(guide: dict) -> str:
    # "<" is escaped so that text from a project can never close the data block and run as code.
    data = json.dumps(guide, ensure_ascii=False).replace("<", "\\u003c")
    title = html.escape(f"{guide['name']} code guide")
    before, after = TEMPLATE.read_text(encoding="utf-8").replace("__TITLE__", title, 1).split("__DATA__")
    return before + data + after
