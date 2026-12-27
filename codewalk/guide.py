"""Turns a linked project into the content of the guide.

Every statement here is worked out from the code, its comments or its README.
"""
import json
import posixpath
import re
from collections import Counter

from codewalk.model import Project
from codewalk.words import LAYERS, TOOLS

LAYER_ORDER = ["ui", "api", "logic", "data", "shared", "outside"]
MAX_NODES = 26
MAX_STOPS = 12
MAX_CODE_LINES = 60
MAX_CODE_TOTAL = 1_500_000        # characters of code kept in one guide


def build_guide(project: Project) -> dict:
    files = project.files
    readme = next((f for f in files.values() if re.fullmatch(r"readme(\.\w+)?", f.path, re.I)), None)
    title, summary = read_intro(readme, project)
    tools = find_tools(project)
    nodes, edges, node_of = build_map(project, tools)
    journeys = build_journeys(project, node_of, tools)
    languages = Counter()
    for file in files.values():
        if file.language != "Project file":
            languages[file.language] += file.lines
    guide = {
        "name": title,
        "summary": summary,
        "stats": {
            "files": sum(f.language != "Project file" for f in files.values()), "lines": sum(languages.values()),
            "functions": sum(s.kind != "class" for f in files.values() if f.layer != "tests" for s in f.symbols),
            "routes": len(project.routes),
        },
        "languages": languages.most_common(6),
        "layers": {k: {"name": v[0], "about": v[1]} for k, v in LAYERS.items()},
        "nodes": nodes, "edges": edges, "journeys": journeys,
        "run": find_run_steps(project, readme),
        "files": describe_files(project, node_of),
        "code": collect_code(project, journeys),
        "notes": project.skipped + limits(project),
        "ai": False,
    }
    guide["path"] = build_path(project, guide, readme)
    guide["words"] = build_words(project, tools)
    guide["practice"] = build_practice(project, journeys)
    return guide


def limits(project):
    notes, languages = [], {f.language for f in project.files.values()}
    patterned = sorted(languages & {"JavaScript", "TypeScript", "Vue", "Svelte", "Java", "C#", "Go", "PHP"})
    listed = sorted(languages & {"Ruby", "Rust", "Kotlin", "Swift", "C", "C++", "Shell", "Notebook"})
    if patterned:
        notes.append(f"{join_words(patterned)} code is read with patterns, so unusual styles of code can be missed.")
    if listed:
        notes.append(f"{join_words(listed)} files are listed, but their functions are not explained yet.")
    return notes


def join_words(items):
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}" if items else ""


def count(number, word, plural=None):
    return f"{number} {word if number == 1 else plural or word + 's'}"


# ---------- introduction ----------

def plain(markdown: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)|<[^>\n]+>", "", markdown)
    text = re.sub(r"\[\s*\]\([^)]*\)", "", text)          # badges that were only an image
    text = re.sub(r"\[([^\]]+)\](?:\([^)]*\)|\[[^\]]*\])", r"\1", text)
    text = re.sub(r"\[([^\]\[]+)\]", r"\1", text)
    return " ".join(re.sub(r"[*`]|(?<!\w)_|_(?!\w)", "", text).split())


def read_intro(readme, project):
    title, summary = project.name, ""
    if readme:
        body = re.sub(r"(?s)```.*?```", "", readme.text)
        heading = re.search(r"^#\s+(.+)$", body, re.M)
        if heading:
            title = plain(heading.group(1)) or title
        for paragraph in re.split(r"\n\s*\n", body):
            text = plain(paragraph)
            if len(text) > 40 and not re.match(r"(see|click|check|note|read)\b", text, re.I) and not paragraph.lstrip().startswith(("#", "-", "*", "|", ">", "1.")):
                summary = text[:420].rsplit(". ", 1)[0].rstrip(".") + "." if len(text) > 420 else text
                break
    if not summary:
        described = [f.doc for f in project.files.values() if f.is_entry and f.doc]
        summary = described[0] if described else "This project has no description in its README, so start with the map below."
    return title, summary


# ---------- tools ----------

def find_tools(project):
    """Returns {display name: {about, kind, files}} for the tools the code uses."""
    found = {}
    for file in project.files.values():
        names = set(file.packages)
        if file.path.endswith("package.json"):
            try:
                data = json.loads(file.text)
                names |= {n for k in ("dependencies", "devDependencies") for n in (data.get(k) or {})}
            except (ValueError, AttributeError, TypeError):
                pass
        elif posixpath.basename(file.path).startswith("requirements"):
            names |= {re.split(r"[<>=~!\[; ]", line.strip())[0].lower() for line in file.text.splitlines() if line.strip()}
        elif file.path.endswith(".csproj"):
            names |= set(re.findall(r'PackageReference Include="([^"]+)"', file.text))
        for name in names:
            if name in TOOLS:
                display, about, kind = TOOLS[name]
                entry = found.setdefault(display, {"about": about, "kind": kind, "files": []})
                if file.path not in entry["files"]:
                    entry["files"].append(file.path)
    return found


# ---------- the map ----------

def build_map(project, tools):
    """Chooses the boxes: one per file, or one per folder when there are many files."""
    shown = [f for f in project.files.values() if f.layer != "tests" and f.language != "Project file" and f.text.strip()]
    key = lambda f: f.path
    if len(shown) > MAX_NODES:
        for depth in range(12, 0, -1):
            key = lambda f, d=depth: "/".join((posixpath.dirname(f.path) or "main folder").split("/")[:d]) + "|" + f.layer
            if len({key(f) for f in shown}) <= MAX_NODES:
                break
    groups = {}
    for file in shown:
        groups.setdefault(key(file), []).append(file)
    if len(groups) > MAX_NODES:
        kept = sorted(groups, key=lambda k: -sum(f.lines for f in groups[k]))[:MAX_NODES]
        project.skipped.append(f"The map shows the {MAX_NODES} largest folders out of {len(groups)}.")
        groups = {k: groups[k] for k in groups if k in kept}

    nodes, node_of = [], {}
    for name, members in groups.items():
        single = "|" not in name
        path = name.split("|")[0]
        nodes.append({
            "id": name, "label": posixpath.basename(path), "path": path, "layer": members[0].layer,
            "entry": any(f.is_entry for f in members), "files": [f.path for f in members],
            "about": describe_file(members[0], project) if single
            else f"{count(len(members), 'file')}, including {join_words([posixpath.basename(f.path) for f in members[:3]])}.",
        })
        node_of.update({f.path: name for f in members})
    labels = Counter(n["label"] for n in nodes)
    for node in nodes:
        if labels[node["label"]] > 1:
            node["label"] = "/".join(node["path"].split("/")[-2:])

    edges = {}
    def connect(a, b, names, kind):
        if a and b and a != b:
            edges.setdefault((a, b, kind), set()).update(n for n in names if n)
    for (a, b), names in project.edges.items():
        connect(node_of.get(a), node_of.get(b), names, "uses")
    for (a, b), names in project.http_edges.items():
        connect(node_of.get(a), node_of.get(b), names, "http")
    for display, tool in tools.items():
        if tool["kind"]:
            users = {node_of[p] for p in tool["files"] if p in node_of}
            if users:
                identity = f"outside:{display}"
                nodes.append({"id": identity, "label": display, "path": display, "layer": "outside", "entry": False, "files": [], "about": tool["about"]})
                for user in users:
                    connect(user, identity, [], "outside")
    return nodes, [{"from": a, "to": b, "kind": k, "names": sorted(n)} for (a, b, k), n in sorted(edges.items())], node_of


# ---------- descriptions ----------

VERBS = {
    "get": "Gets", "fetch": "Fetches", "find": "Finds", "load": "Loads", "read": "Reads", "list": "Lists",
    "create": "Creates", "add": "Adds", "save": "Saves", "update": "Updates", "delete": "Deletes", "remove": "Removes",
    "send": "Sends", "parse": "Reads", "validate": "Checks", "check": "Checks", "is": "Tells whether it is",
    "has": "Tells whether it has", "calculate": "Calculates", "compute": "Calculates", "handle": "Handles", "on": "Runs on",
    "render": "Draws", "show": "Shows", "build": "Builds", "make": "Makes", "init": "Sets up", "setup": "Sets up",
    "generate": "Generates", "convert": "Converts", "format": "Formats", "start": "Starts", "run": "Runs", "set": "Sets",
}


def words_in(name):
    return [w.lower() for w in re.findall(r"[A-Z]?[a-z0-9]+|[A-Z]+(?![a-z])", name)]


def describe_symbol(symbol) -> tuple:
    """Returns (description, True if it is only a guess from the name)."""
    if symbol.doc:
        return symbol.doc, False
    if symbol.kind == "handler":
        return f"Answers {symbol.name}.", False
    last = symbol.name.split(".")[-1]
    words = words_in(last)
    if last in {"__init__", "constructor"}:
        return "Sets up a new object.", False
    if symbol.kind == "class":
        return f"Groups what the code needs for “{' '.join(words)}”.", True
    if words and words[0] in VERBS and len(words) > 1:
        return f"{VERBS[words[0]]} {' '.join(words[1:])}.", True
    return f"The code has no comment here. The name suggests “{' '.join(words)}”.", True


def describe_file(file, project) -> str:
    if file.doc:
        return file.doc
    mine = [r for r in project.routes if r.file == file.path]
    if mine:
        return f"Answers {count(len(mine), 'web address', 'web addresses')}."
    main = [s.name for s in file.symbols if "." not in s.name][:3]
    if main:
        return f"Contains {join_words(main)}."
    heading = re.search(r"<title>([^<{]{2,80})</title>", file.text) if file.language == "HTML" else None
    if heading:
        return f"The web page titled “{heading.group(1).strip()}”."
    return {"HTML": "A web page.", "CSS": "The styles of the page.", "SQL": "Database commands."}.get(
        file.language, f"A {file.language} file.")


def code_of(file, symbol):
    lines = file.text.split("\n")[symbol.line - 1:symbol.end]
    cut = len(lines) > MAX_CODE_LINES
    indent = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
    return {"start": symbol.line, "text": "\n".join(l[indent:] for l in lines[:MAX_CODE_LINES]), "cut": len(lines) - MAX_CODE_LINES if cut else 0}


def collect_code(project, journeys):
    """Keeps the code of each function once. Functions on a trip come first."""
    wanted = [(s["file"], s["name"]) for j in journeys for s in j["stops"]]
    wanted += [(f.path, s.name) for f in project.files.values() for s in f.symbols]
    code, size = {}, 0
    for path, name in dict.fromkeys(wanted):
        file = project.files[path]
        piece = code_of(file, file.symbol(name))
        size += len(piece["text"])
        if size > MAX_CODE_TOTAL:
            project.skipped.append("This project is large, so the code of some functions is not shown.")
            break
        code[f"{path}::{name}"] = piece
    return code


def calling_line(file, symbol, target):
    """Finds the line in a function that calls the next one, to highlight it."""
    name = re.escape(target.split(".")[-1])
    lines = file.text.split("\n")
    for pattern in (rf"\b{name}\s*(?:<[^>]*>)?\(", rf"\b{name}\b"):
        for number in range(symbol.line + (symbol.end > symbol.line), symbol.end + 1):
            line = lines[number - 1]
            if re.search(pattern, line) and not line.lstrip().startswith(("#", "//", "*", "/*", '"""')):
                return number
    return None


def describe_files(project, node_of):
    callers = {}
    for file in project.files.values():
        for symbol in file.symbols:
            for target in symbol.targets:
                callers.setdefault(tuple(target), []).append([file.path, symbol.name])
    used_by = {}
    for a, b in list(project.edges) + list(project.http_edges):
        used_by.setdefault(b, set()).add(a)
    result = []
    for file in project.files.values():
        if file.language == "Project file" or not file.text.strip():
            continue
        symbols = []
        for symbol in file.symbols:
            about, guess = describe_symbol(symbol)
            symbols.append({
                "name": symbol.name, "kind": symbol.kind, "line": symbol.line, "signature": symbol.signature,
                "about": about, "guess": guess, "calls": [list(t) for t in symbol.targets],
                "callers": callers.get((file.path, symbol.name), []), "errors": symbol.errors,
            })
        result.append({
            "path": file.path, "language": file.language, "layer": file.layer, "lines": file.lines,
            "about": describe_file(file, project), "node": node_of.get(file.path), "symbols": symbols,
            "uses": sorted({b for a, b in list(project.edges) + list(project.http_edges) if a == file.path}),
            "usedBy": sorted(used_by.get(file.path, [])),
        })
    return result


# ---------- following one request ----------

def build_journeys(project, node_of, tools):
    """Follows each route from the click on the screen to the last function it reaches."""
    files, journeys = project.files, []
    callers = {}
    for file in files.values():
        if file.layer != "tests":
            for symbol in file.symbols:
                for target in symbol.targets:
                    callers.setdefault(target, []).append((file.path, symbol.name))
    stores = {p: name for name, t in tools.items() if t["kind"] for p in t["files"]}

    for route in project.routes:
        stops, visited = [], set()

        def add(path, name, by, how, at=None):
            """Adds a stop and returns its position. `by` is the position of the stop that calls it."""
            symbol = files[path].symbol(name)
            if not symbol or symbol.kind == "class" or (path, name) in visited or len(stops) >= MAX_STOPS:
                return None
            visited.add((path, name))
            about, guess = describe_symbol(symbol)
            next_names = [t[1] for t in symbol.targets if files[t[0]].symbol(t[1]).kind != "class"]
            if by is not None and at is None:
                caller = files[stops[by]["file"]]
                at = calling_line(caller, caller.symbol(stops[by]["name"]), name)
            body = "\n".join(files[path].text.split("\n")[symbol.line - 1:symbol.end])
            stops.append({
                "file": path, "name": name, "node": node_of.get(path), "how": how, "by": by, "at": at,
                "from": stops[by]["node"] if by is not None else None,
                "about": about, "guess": guess, "calls": list(dict.fromkeys(next_names)), "errors": symbol.errors,
                "store": stores.get(path) if re.search(r"\b(execute\w*|query|find\w*|insert\w*|connect|commit)\s*\(", body) else None,
            })
            return len(stops) - 1

        chain, request_line = page_side(route, project, callers)
        previous = None
        for path, name in chain:
            previous = add(path, name, previous, "call")

        def follow(path, name, by, how, at=None):
            position = add(path, name, by, how, at)
            if position is not None:
                for target in files[path].symbol(name).targets:
                    follow(*target, position, "call")

        follow(route.file, route.handler, previous, "http" if chain else "start", request_line)
        if not any(s["file"] == route.file for s in stops):
            continue
        journeys.append({"method": route.method, "path": route.path, "stops": stops, "full": len(stops) >= MAX_STOPS})
    journeys.sort(key=lambda j: (-any(s["how"] == "http" for s in j["stops"]), -len({s["file"] for s in j["stops"]}), -len(j["stops"])))
    return journeys[:40]


def page_side(route, project, callers):
    """Finds the page function that sends this request, what calls it, and the line that sends it."""
    wanted = f"{route.method} {route.path}"
    for (path, target), names in project.http_edges.items():
        if target != route.file or wanted not in names:
            continue
        file = project.files[path]
        for call in file.http_calls:
            inside = [s for s in file.symbols if s.kind != "class" and s.line <= call.line <= s.end]
            if not inside or call.method != route.method or not same_ending(call.path, route.path):
                continue
            chain = [(path, max(inside, key=lambda s: s.line).name)]
            while len(chain) < 3:
                above = [c for c in callers.get(chain[0], []) if c not in chain]
                if not above:
                    break
                chain.insert(0, above[0])
            return chain, call.line
    return [], None


def same_ending(called, answered):
    shape = lambda p: ["*" if re.search(r"[{:<\[]", x) else x.lower() for x in p.strip("/").split("/") if x]
    a, b = shape(re.sub(r"^(https?://[^/]+|\{\}(?=/))", "", called)), shape(answered)
    return len(a) <= len(b) and all(x == y or "*" in (x, y) for x, y in zip(reversed(a), reversed(b)))


# ---------- running it ----------

def find_run_steps(project, readme):
    steps, source = [], ""
    if readme:
        for heading, body in re.findall(r"(?ms)^#{1,4}\s+([^\n]+)\n(.*?)(?=^#{1,4}\s|\Z)", re.sub(r"(?m)^#(?=.*$)(?![# ])", "\u200b#", readme.text)):
            if re.search(r"run|install|set\s?up|start|usage|quick|test|develop|build", heading, re.I):
                for block in re.findall(r"(?s)```(?:bash|sh|shell|console|powershell|cmd)?[ \t]*\n(.*?)```", body):
                    steps.append({"title": plain(heading), "code": block.strip()})
        source = "From the project's README."
    if not steps:
        source = "Worked out from the project's files, because the README has no commands. Check them before you rely on them."
        for path, file in project.files.items():
            folder, base = posixpath.split(path)
            enter = f"cd {folder}\n" if folder else ""
            if base == "requirements.txt":
                steps.append({"title": "Install the Python packages", "code": f"{enter}pip install -r requirements.txt"})
            elif base == "package.json":
                try:
                    scripts = json.loads(file.text).get("scripts") or {}
                except (ValueError, AttributeError):
                    scripts = {}
                start = next((s for s in ("dev", "start", "serve") if s in scripts), None)
                steps.append({"title": "Install and start the JavaScript part", "code": f"{enter}npm install" + (f"\nnpm run {start}" if start else "")})
            elif base.endswith(".csproj"):
                steps.append({"title": f"Start {base[:-7]}", "code": f"{enter}dotnet run"})
            elif base == "go.mod":
                steps.append({"title": "Start the Go program", "code": f"{enter}go run ."})
            elif base == "pom.xml":
                steps.append({"title": "Build the Java project", "code": f"{enter}mvn package"})
            elif base in {"docker-compose.yml", "docker-compose.yaml", "compose.yaml", "compose.yml"}:
                steps.append({"title": "Start everything with Docker", "code": f"{enter}docker compose up"})
    settings = {}
    pattern = r"""(?:environ(?:\.get\(|\[)|getenv\(|Getenv\(|GetEnvironmentVariable\()\s*["'](\w+)["']|process\.env\.(\w+)"""
    for file in project.files.values():
        if file.layer != "tests":
            for a, b in re.findall(pattern, file.text):
                settings.setdefault(a or b, file.path)
    return {"steps": steps[:8], "source": source if steps else "", "settings": [{"name": n, "file": p} for n, p in settings.items()]}


# ---------- learning path ----------

def build_path(project, guide, readme):
    """Puts the files in the order a newcomer should read them."""
    files = project.files
    code = [f for f in files.values() if f.language != "Project file" and f.text.strip()]
    used = Counter(b for (a, b) in project.edges if files[a].layer != "tests")
    by_use = lambda group: sorted(group, key=lambda f: (-used[f.path], -f.lines))
    steps = []

    def step(title, why, items, look, question="", answer=""):
        steps.append({"title": title, "why": why, "items": items, "look": look, "question": question, "answer": answer})

    def reading(group, limit=4):
        return [{"file": f.path, "about": describe_file(f, project)} for f in group[:limit]]

    ends = join_words([LAYERS[l][0].lower() for l in LAYER_ORDER if any(n["layer"] == l for n in guide["nodes"])])
    step("Get the big picture", "Know what the project does before you read any code.",
         [{"file": readme.path, "about": "The project's own introduction."}] if readme else [],
         ["Read the introduction, then look at the map for a minute.", f"The map has these parts, from top to bottom: {ends}."],
         "Can you say in one sentence what this project does?", guide["summary"])
    if guide["run"]["steps"]:
        step("Run it and use it", "Code is easier to read once you have seen it work.", [],
             ["Follow the commands under “Run it”.", "Use the app the way a normal user would, and note each thing it does."])

    shapes = by_use([f for f in code if f.layer == "data" and any(s.kind == "class" for s in f.symbols)])
    if shapes:
        kinds = [s for s in shapes[0].symbols if s.kind == "class"]
        step("Learn the shapes of the data", "These names appear everywhere else, so learn them first.", reading(shapes),
             [f"{s.name}: {describe_symbol(s)[0]}" for s in kinds[:5]],
             f"Which files use {posixpath.basename(shapes[0].path)}?",
             join_words(sorted(posixpath.basename(a) for (a, b) in project.edges if b == shapes[0].path)) + "." if used[shapes[0].path] else "No other file uses it directly.")

    doors = sorted([f for f in code if f.is_entry], key=lambda f: LAYER_ORDER.index(f.layer) != 1)
    if doors:
        door = doors[0]
        linked = sorted(posixpath.basename(b) for (a, b) in project.edges if a == door.path)
        step("Find where it starts", "Everything the program does begins here.", reading(doors, 3),
             ["Look for the lines that connect the other files together."] + [f"{s.name}: {describe_symbol(s)[0]}" for s in door.symbols[:3] if s.kind != "class"],
             f"Which files does {posixpath.basename(door.path)} connect to?", f"{join_words(linked)}." if linked else "It does not import other project files.")

    if guide["journeys"]:
        journey = guide["journeys"][0]
        names = [s["name"] for s in journey["stops"]]
        handler = next(s for s in journey["stops"] if s["how"] in ("http", "start"))
        step("Follow one request from start to end", "One complete trip teaches you more than reading ten files alone.",
             [{"file": p, "about": describe_file(files[p], project)} for p in dict.fromkeys(s["file"] for s in journey["stops"])],
             [f"On the map, choose {journey['method']} {journey['path']} and step through its {len(names)} stops.", "At each stop, ask: what comes in, what goes out, and who is called next?"],
             f"What does {handler['name']} call directly?", f"{join_words(handler['calls'])}." if handler["calls"] else "Nothing else in this project.")

    logic = by_use([f for f in code if f.layer == "logic" and f.symbols])
    if logic:
        busiest = [s for f in logic[:3] for s in f.symbols if s.kind != "class"]
        chosen = max(busiest, key=lambda s: s.end - s.line, default=None)
        step("Understand the rules", "This is the part that makes the project different from any other.", reading(logic),
             [f"{s.name}: {describe_symbol(s)[0]}" for s in busiest[:5]],
             f"Without looking, what does {chosen.name} do?" if chosen else "", describe_symbol(chosen)[0] if chosen else "")

    keepers = by_use([f for f in code if f.layer == "data" and f not in shapes])
    if keepers:
        step("See how data is saved", "Now find out where information lives when the program is closed.", reading(keepers),
             ["Match each save or load function to the request that needs it."])
    screens = by_use([f for f in code if f.layer == "ui"])
    if screens:
        step("Read the screen", "You know what the server offers. Now see how the page uses it.", reading(screens),
             ["Find the code that runs when a button is pressed.", "Find where the page calls the server."])
    tests = [f for f in code if f.layer == "tests"]
    if tests:
        step("Let the tests confirm it", "Tests are small examples of how the code should behave.", reading(tests),
             ["Read each test's name first. It says what must stay true.", "Change an expected value, run the tests, and read the failure. Then change it back."])
    step("Make your first change", "Changing something is the real proof that you understand it.", [],
         ["Pick a task from “Practice”, starting with the first one."])
    return steps


# ---------- words and practice ----------

def build_words(project, tools):
    words = [{"word": name, "about": t["about"], "where": t["files"][:4]} for name, t in sorted(tools.items())]
    ideas = []
    if project.routes:
        ideas.append(("Route", f"A web address joined to the function that answers it. Here, {project.routes[0].method} {project.routes[0].path} runs {project.routes[0].handler}.", [project.routes[0].file]))
    repos = [f.path for f in project.files.values() if re.search(r"repo(sitory)?(\.|_|$)", posixpath.basename(f.path), re.I)]
    if repos:
        ideas.append(("Repository", "A file that hides the database from the rest of the code. Others ask it for data and never write SQL themselves.", repos[:4]))
    services = [f.path for f in project.files.values() if f.layer == "logic" and "service" in f.path.lower() and f.text.strip()]
    if services:
        ideas.append(("Service", "Code that holds the rules of the project, kept apart from web pages and databases so it is easy to test.", services[:4]))
    waiting = [f.path for f in project.files.values() if re.search(r"\basync\b", f.text) and f.layer != "tests" and f.language != "Project file"]
    if waiting:
        ideas.append(("Async and await", "A way to wait for something slow, such as the network, without freezing everything else.", waiting[:4]))
    return [{"word": w, "about": a, "where": p} for w, a, p in ideas] + words


def build_practice(project, journeys):
    files, tasks = project.files, []
    tested = {tuple(t) for f in files.values() if f.layer == "tests" for s in f.symbols for t in s.targets}
    logic = [(f, s) for f in files.values() if f.layer in ("logic", "shared") for s in f.symbols if s.kind == "function" and s.end - s.line >= 1]
    journey = journeys[0] if journeys else None
    if journey:
        checks = [(s, e) for j in journeys for s in j["stops"] for e in s["errors"] if ": " in e]
        if checks:
            stop, error = checks[0]
            tasks.append({"level": "Easy", "title": "Change an error message", "file": stop["file"],
                          "how": f"In {stop['name']}, find the message “{error.split(': ', 1)[1]}”. Make it more helpful, then cause the error yourself and see your new words."})
    untested = [(f, s) for f, s in logic if (f.path, s.name) not in tested]
    if untested:
        f, s = max(untested, key=lambda p: p[1].end - p[1].line)
        tasks.append({"level": "Easy", "title": f"Write a test for {s.name}", "file": f.path,
                      "how": "No test calls this function directly. Pick a simple input, work out the answer on paper, and check that the function agrees."})
    if journey:
        last = next((s for s in reversed(journey["stops"]) if s["from"] and s["how"] == "call"), None)
        if last:
            tasks.append({"level": "Medium", "title": "Predict, then break it", "file": last["file"],
                          "how": f"Write down what will go wrong if {last['name']} returns nothing. Then make it so, run the app, and compare. Undo it afterwards."})
    counts = Counter(b for (a, b), names in project.edges.items() if files[b].layer == "data" and any((x := files[b].symbol(n)) and x.kind == "class" for n in names))
    if counts:
        path = counts.most_common(1)[0][0]
        users = {}
        for (a, b), names in project.edges.items():
            if b == path and files[a].layer != "tests":
                for n in names:
                    if (x := files[b].symbol(n)) and x.kind == "class":
                        users.setdefault(n, []).append(posixpath.basename(a))
        name, where = max(users.items(), key=lambda i: (len(i[1]), i[0]), default=(None, None))
        if name:
            tasks.append({"level": "Medium", "title": f"Add a field to {name}", "file": path,
                          "how": f"Add one new piece of information and carry it all the way through. Start with the files that use {name}: {join_words(sorted(where))}."})
    if journey:
        route = f"{journey['method']} {journey['path']}"
        handler = next(s for s in journey["stops"] if s["how"] in ("http", "start"))
        tasks.append({"level": "Harder", "title": "Add a new request of your own", "file": handler["file"],
                      "how": f"Use {route} as your example. Build yours from the same parts, one stop at a time, and test each stop before the next."})
    return tasks
