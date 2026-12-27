"""The command line: `codewalk explain <project>` and `codewalk serve`."""
import argparse
import json
import re
import sys
from pathlib import Path

from codewalk import __version__
from codewalk.pipeline import explain
from codewalk.render import render
from codewalk.source import SourceError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="codewalk", description="Turn any codebase into a guide that is easy to learn from.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    one = commands.add_parser("explain", help="create a guide for one project")
    one.add_argument("source", help="a folder, a .zip file or a GitHub link")
    one.add_argument("-o", "--output", help="where to save the guide (default: <name>-guide.html)")
    one.add_argument("--ai", action="store_true", help="let Claude write clearer explanations (sends the code to the Claude API)")
    one.add_argument("--model", default="", help="which Claude model to use")
    one.add_argument("--json", action="store_true", help="save the raw content as JSON instead of a page")

    web = commands.add_parser("serve", help="open the web app on this computer")
    web.add_argument("--port", type=int, default=8765)

    args = parser.parse_args(argv)
    if args.command == "serve":
        import uvicorn
        print(f"Open http://127.0.0.1:{args.port} in your browser. Press Ctrl+C to stop.")
        uvicorn.run("codewalk.web:app", host="127.0.0.1", port=args.port, log_level="warning")
        return 0

    try:
        guide = explain(args.source, args.ai, args.model)
    except SourceError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    slug = re.sub(r"[^\w-]+", "-", guide["name"]).strip("-").lower() or "project"
    output = Path(args.output or f"{slug}-guide.{'json' if args.json else 'html'}")
    output.write_text(json.dumps(guide, indent=2, ensure_ascii=False) if args.json else render(guide), encoding="utf-8")
    for note in guide["notes"]:
        print(f"Note: {note}")
    print(f"Saved {output} ({guide['stats']['files']} files, {len(guide['journeys'])} requests to follow)")
    return 0
