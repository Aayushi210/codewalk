"""Used by the live site, where Codewalk runs inside the visitor's own browser.

The page downloads the files, and this module chooses them and makes the guide.
"""
import re

from codewalk.link import TEST_PATH
from codewalk.pipeline import explain
from codewalk.render import render
from codewalk.scan import MAX_BYTES, is_wanted
from codewalk.source import read_link

MAX_DOWNLOADS = 700
MAX_TOTAL = 20_000_000

__all__ = ["choose", "make", "read_link"]


def choose(tree: list):
    """Picks which files of a repository to download. Returns (paths, notes)."""
    wanted = [f for f in tree if f["type"] == "blob" and f.get("mode") != "120000" and is_wanted(f["path"])]
    small = [f for f in wanted if f.get("size", 0) <= MAX_BYTES]
    notes = [f"{len(wanted) - len(small)} file(s) larger than 400 KB were left out."] if len(small) < len(wanted) else []
    # Introductions first, then the main code, then tests
    small.sort(key=lambda f: (not re.match(r"readme", f["path"], re.I), bool(TEST_PATH.search(f["path"])), f["path"].count("/"), f["path"]))
    chosen, total = [], 0
    for file in small:
        total += file.get("size", 0)
        if len(chosen) >= MAX_DOWNLOADS or total > MAX_TOTAL:
            notes.append(f"This is a large project, so {len(chosen)} of its {len(small)} code files were read. "
                         "Install Codewalk to read all of them.")
            break
        chosen.append(file["path"])
    return chosen, notes


def make(source: str, notes: list) -> str:
    """Makes the guide page for a folder or a .zip file."""
    return render(explain(source, extra_notes=tuple(notes)))
