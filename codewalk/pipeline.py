"""The whole journey in one place: files -> links -> guide -> page."""
from codewalk import ai
from codewalk.guide import build_guide
from codewalk.link import build
from codewalk.scan import scan
from codewalk.source import SourceError, open_source


def explain(source: str, use_ai: bool = False, model: str = "", extra_notes: tuple = ()) -> dict:
    """Builds the guide for a folder, a .zip file or a GitHub link."""
    with open_source(source) as (folder, name):
        files, notes = scan(folder)
        notes += extra_notes
    if not any(f.language != "Project file" for f in files.values()):
        raise SourceError("No code files were found there.")
    guide = build_guide(build(name, files, notes))
    if use_ai:
        try:
            ai.improve(guide, files, model)
        except ai.AIError as error:
            guide["notes"].insert(0, f"Claude's explanations were skipped. {error}")
    return guide
