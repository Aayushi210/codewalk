"""Gets a project's files from a folder, a zip or a GitHub link, safely.

A project is untrusted input: nothing in it is ever run, links that point outside
the folder are ignored, and size limits stop a huge or hostile archive.
"""
import os
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile
from contextlib import contextmanager
from pathlib import Path

GITHUB_LINK = re.compile(
    r"^(?:(?:https?://)?(?:www\.)?github\.com/|git@github\.com:)?"      # the site, however it was copied
    r"([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9._-]{1,100}?)(?:\.git)?"  # owner/repository
    r"(?:/(?:tree|blob)/([A-Za-z0-9_][A-Za-z0-9._-]{0,200})(?:/[^?#\s]*)?)?"  # a branch, and maybe a file in it
    r"/?(?:[?#]\S*)?$"
)
MAX_UNZIPPED = 200 * 1024 * 1024
MAX_ENTRIES = 20_000


class SourceError(Exception):
    """A problem the user can fix, with a message written for them."""


def read_link(link: str):
    """Returns (owner, repository, branch or None), or None if this is not a GitHub link."""
    match = GITHUB_LINK.match(link.strip())
    if not match or match.group(2) in {".", ".."}:
        return None
    return match.groups()


@contextmanager
def open_source(source: str):
    """Yields (folder, project name). Downloads are removed afterwards."""
    looks_like_link = source.startswith(("http://", "https://", "git@", "github.com/", "www.github.com/"))
    if looks_like_link or (read_link(source) and not Path(source).expanduser().exists()):
        with tempfile.TemporaryDirectory() as temp:
            yield clone_github(source, Path(temp))
        return
    path = Path(source).expanduser().resolve()
    if path.is_dir():
        yield path, path.name
    elif path.is_file() and path.suffix.lower() == ".zip":
        with tempfile.TemporaryDirectory() as temp:
            folder = unzip(path, Path(temp))
            yield folder, folder.name if folder != Path(temp) else path.stem
    else:
        raise SourceError(f"Cannot find a folder or .zip file at {source}")


def clone_github(link: str, temp: Path):
    """Downloads only the newest version of a repository."""
    found = read_link(link)
    if not found:
        raise SourceError("Use a link like https://github.com/owner/repository")
    if not shutil.which("git"):
        raise SourceError("Git is not installed. Install it, or use a .zip file instead.")
    owner, repo, branch = found
    folder = temp / "repo"
    try:
        done = subprocess.run(
            ["git", "clone", "--quiet", "--depth", "1", *(["--branch", branch] if branch else []), "--",
             f"https://github.com/{owner}/{repo}.git", str(folder)],
            capture_output=True, text=True, timeout=180,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"},
        )
    except subprocess.TimeoutExpired:
        raise SourceError("The download took more than 3 minutes. Try a .zip file instead.")
    if done.returncode:
        raise SourceError(
            f"Could not download {owner}/{repo}. Check the link. "
            "For a private repository, download it as a .zip and use that."
        )
    return folder, repo


def unzip(archive: Path, target: Path) -> Path:
    """Unpacks a zip. Refuses files that would land outside the target folder."""
    try:
        with zipfile.ZipFile(archive) as z:
            entries = z.infolist()
            if len(entries) > MAX_ENTRIES or sum(e.file_size for e in entries) > MAX_UNZIPPED:
                raise SourceError("This zip is too large (limit: 20,000 files or 200 MB unpacked).")
            for entry in entries:
                if stat.S_ISLNK(entry.external_attr >> 16):
                    continue
                if not (target / entry.filename).resolve().is_relative_to(target.resolve()):
                    raise SourceError("This zip contains unsafe file paths, so it was not opened.")
                z.extract(entry, target)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError):
        raise SourceError("This file is not a zip that can be opened.")
    inside = [p for p in target.iterdir() if p.name != "__MACOSX"]
    return inside[0] if len(inside) == 1 and inside[0].is_dir() else target
