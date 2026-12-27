"""Walks a project folder and keeps the files worth explaining."""
import os
import re
from pathlib import Path

from codewalk.model import SourceFile

LANGUAGES = {
    ".py": "Python", ".js": "JavaScript", ".mjs": "JavaScript", ".cjs": "JavaScript",
    ".jsx": "JavaScript", ".ts": "TypeScript", ".tsx": "TypeScript", ".java": "Java",
    ".cs": "C#", ".go": "Go", ".php": "PHP", ".html": "HTML", ".vue": "Vue",
    ".svelte": "Svelte", ".css": "CSS", ".scss": "CSS", ".sql": "SQL", ".rb": "Ruby",
    ".rs": "Rust", ".kt": "Kotlin", ".swift": "Swift", ".c": "C", ".h": "C",
    ".cpp": "C++", ".hpp": "C++", ".sh": "Shell", ".ipynb": "Notebook",
}
PROJECT_FILES = {
    "package.json", "requirements.txt", "pyproject.toml", "Dockerfile", "docker-compose.yml",
    "docker-compose.yaml", "compose.yaml", "compose.yml", "pom.xml", "build.gradle", "go.mod",
    "composer.json", "Makefile", "Gemfile", "Cargo.toml",
}
SKIP_FOLDERS = {
    "node_modules", "venv", "env", "__pycache__", "dist", "build", "out", "target", "bin",
    "obj", "vendor", "coverage", "site-packages", "bower_components", "migrations", "Migrations",
}
KEEP_HIDDEN = {".github"}
GENERATED = re.compile(r"(\.min\.(js|css)|\.d\.ts|\.Designer\.cs|\.g\.cs|_pb2\.py|\.bundle\.js)$")
SECRET = re.compile(
    r"""((?:api[_-]?key|secret|passwd|password|token|private[_-]?key)["']?\s*[:=]\s*)(["'])[^"'\n]{6,}\2""", re.I
)
KNOWN_KEYS = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|xox[abp]-[0-9A-Za-z-]{10,})"
)
MAX_BYTES = 400_000
MAX_FILES = 3_000


def hide_secrets(text: str) -> str:
    """Replaces likely passwords and keys, so they never reach a guide or an AI."""
    text = SECRET.sub(r"\1\2[hidden]\2", text)
    return KNOWN_KEYS.sub("[hidden]", text)


def scan(folder: Path):
    """Returns ({path: SourceFile}, notes about anything left out)."""
    files, too_big, capped = {}, 0, False
    for root, folders, names in os.walk(folder, followlinks=False):
        folders[:] = sorted(
            f for f in folders
            if f not in SKIP_FOLDERS and (not f.startswith(".") or f in KEEP_HIDDEN)
        )
        for name in sorted(names):
            full = Path(root, name)
            language = LANGUAGES.get(full.suffix.lower())
            is_readme = name.lower().startswith("readme")
            wanted = language or name in PROJECT_FILES or is_readme or name.endswith(".csproj")
            if not wanted or full.is_symlink() or GENERATED.search(name):
                continue
            if full.stat().st_size > MAX_BYTES:
                too_big += 1
                continue
            if len(files) >= MAX_FILES:
                capped = True
                break
            path = full.relative_to(folder).as_posix()
            text = full.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").lstrip("\ufeff")
            files[path] = SourceFile(path, language or "Project file", hide_secrets(text))
    notes = []
    if too_big:
        notes.append(f"{too_big} file(s) larger than 400 KB were left out.")
    if capped:
        notes.append(f"Only the first {MAX_FILES:,} files were read.")
    return files, notes
