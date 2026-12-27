"""Connects the files: who imports whom, who calls whom, which page calls which route."""
import posixpath
import re

from codewalk import parse_braces, parse_python
from codewalk.model import Project

JS_ENDINGS = ("", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".vue", ".svelte", "/index.js", "/index.ts", "/index.jsx", "/index.tsx")
TEST_PATH = re.compile(r"(^|/)(tests?|__tests__|specs?|e2e)(/|$)|(^|/)test_|_test\.|\.(test|spec)\.|Tests?\.(cs|java)$", re.I)
WORDS = {
    "ui": {"web", "frontend", "client", "clientapp", "components", "component", "pages", "screens", "static", "public", "templates", "hooks", "ui", "wwwroot", "layouts"},
    "api": {"routes", "route", "routers", "router", "controllers", "controller", "endpoints", "handlers", "handler", "api", "middleware", "middlewares"},
    "logic": {"services", "service", "domain", "core", "usecases", "logic", "agents", "engine", "features"},
    "data": {"storage", "repositories", "repository", "repo", "repos", "db", "database", "dao", "models", "model", "entities", "entity", "schemas", "schema", "persistence", "data", "dto", "dtos"},
    "shared": {"config", "settings", "utils", "util", "helpers", "helper", "common", "shared", "constants", "types", "lib", "logging"},
}
UI_LANGUAGES = {"HTML", "CSS", "Vue", "Svelte"}


def build(name: str, files: dict, notes: list) -> Project:
    """Parses every file and links them into one project."""
    project = Project(name, files, skipped=notes)
    raw_routes, prefixes, mounts = [], {}, []
    for file in files.values():
        if file.language == "Python":
            found, routers, used = parse_python.parse(file, lambda m, level, f=file: python_module(m, level, f.path, files))
            raw_routes += found
            prefixes.update({(file.path, k): v for k, v in routers.items()})
            mounts += [(file, target, prefix) for target, prefix in used]
        elif file.language in parse_braces.SUPPORTED:
            found, used = parse_braces.parse(file)
            raw_routes += found
            mounts += [(file, target, prefix) for target, prefix in used]
            if file.language in parse_braces.JS:
                link_js_imports(file, files)
    link_html(files)
    join_routes(project, raw_routes, prefixes, mounts)
    link_types(files)
    failed = sum(f.parse_failed for f in files.values())
    if failed:
        project.skipped.append(f"{failed} Python file(s) have a syntax error, so their contents are not explained.")
    for file in files.values():
        for local, (path, symbol) in file.imports.items():
            if path != file.path:
                project.edges.setdefault((file.path, path), set()).add(symbol or "")
    resolve_calls(project)
    for file in files.values():
        file.layer = choose_layer(file, project)
        file.is_entry = is_entry(file, project)
    link_http(project)
    return project


def python_module(module, level, path, files):
    """Finds the project file for a Python import, or None for an outside package."""
    folder = posixpath.dirname(path)
    parts = module.replace(".", "/") if module else ""
    if level:
        for _ in range(level - 1):
            folder = posixpath.dirname(folder)
        roots = [folder]
    else:
        roots = ["", "src", folder]
        while folder:                     # a project can sit in a subfolder, like backend/
            folder = posixpath.dirname(folder)
            roots.append(folder)
    for root in roots:
        base = posixpath.join(root, parts).strip("/")
        for candidate in (f"{base}.py", f"{base}/__init__.py" if base else "__init__.py"):
            if candidate in files and (parts or level):
                return candidate
    return None


def link_js_imports(file, files):
    for module, names in parse_braces.js_imports(file.text):
        if module.startswith((".", "/", "@/", "~/")):
            if module.startswith("."):
                bases = [posixpath.normpath(posixpath.join(posixpath.dirname(file.path), module))]
            else:
                tail = module.lstrip("@~/")
                top = file.path.split("/src/")[0] if "/src/" in file.path else ""
                bases = [tail, f"src/{tail}", posixpath.join(top, "src", tail)]
            stems = bases + [re.sub(r"\.js$", "", b) for b in bases]
            path = next((b + e for b in stems for e in JS_ENDINGS if b + e in files), None)
            if path:
                for local, exported in (names or {f"import {path}": None}).items():
                    file.imports[local] = (path, exported)
        else:
            bits = module.removeprefix("node:").split("/")
            file.packages.add("/".join(bits[:2]) if module.startswith("@") else bits[0])


def link_html(files):
    for file in files.values():
        if file.language == "HTML":
            for link in re.findall(r"""<(?:script|link)\b[^>]*?\b(?:src|href)=["']([^"':?#]+)""", file.text):
                path = posixpath.normpath(posixpath.join(posixpath.dirname(file.path), link.lstrip("/")))
                if path in files:
                    file.imports[f"import {path}"] = (path, None)


def link_types(files):
    """Java, C#, Go and PHP: a file uses another when it mentions a type or function from it."""
    for language in ("Java", "C#", "Go", "PHP"):
        group = [f for f in files.values() if f.language == language]
        owner = {}
        for file in group:
            for symbol in file.symbols:
                if symbol.kind == "class" or (language == "Go" and symbol.name[:1].isupper()):
                    owner.setdefault(symbol.name, file.path)
        for file in group:
            if language == "Go":
                quoted = re.findall(r'"([\w.\-/]+)"', file.text.split("func ")[0])
                file.packages |= {q for q in quoted if "/" in q}
            elif language == "Java":
                file.packages |= {".".join(i.split(".")[:3]) for i in re.findall(r"^import\s+(?:static\s+)?([\w.]+)", file.text, re.M)}
            elif language == "C#":
                file.packages |= set(re.findall(r"^\s*(?:global\s+)?using\s+([\w.]+);", file.text, re.M))
            for word in dict.fromkeys(re.findall(r"\b[A-Za-z_]\w+\b", parse_braces.mask(file.text))):
                if word in owner and owner[word] != file.path:
                    file.imports.setdefault(word, (owner[word], word))


def join_routes(project, raw_routes, prefixes, mounts):
    """Builds full addresses, such as /api + /groups + /{id}."""
    outer = {}
    for file, target, prefix in mounts:
        head, _, tail = target.partition(".")
        path, symbol = file.imports.get(target) or file.imports.get(head) or (file.path, target)
        outer[(path, symbol or tail or None)] = prefix
    for owner, route in raw_routes:
        before = outer.get((route.file, owner), "") if owner else outer.get((route.file, None), "")
        inner = prefixes.get((route.file, owner), "")
        route.path = re.sub(r"/{2,}", "/", "/" + (before + inner + "/" + route.path).strip("/"))
        if not TEST_PATH.search(route.file):
            project.routes.append(route)


def resolve_calls(project):
    """Matches each call to the function it reaches, when that is clear from the code."""
    files = project.files
    methods = {}
    for file in files.values():
        for symbol in file.symbols:
            methods.setdefault((file.path, symbol.name.split(".")[-1]), []).append(symbol)

    def biggest(found):
        return max(found, key=lambda s: s.end - s.line).name if found else None

    built_from = implementers(files)
    for file in files.values():
        neighbours = list(dict.fromkeys(path for path, _ in file.imports.values()))
        neighbours += [p for name in file.imports for p in built_from.get(name, []) if p not in neighbours and p != file.path]
        for symbol in file.symbols:
            for call in symbol.calls:
                head, _, rest = call.partition(".")
                last = call.split(".")[-1]
                hit = None
                known = next((file.imports[k] for k in (call, call.rpartition(".")[0], head) if k in file.imports), None)
                if known:
                    path, exported = known
                    wanted = (exported if not rest else f"{exported}.{last}") if exported else (last if rest else head)
                    target = files[path]
                    if target.symbol(wanted):
                        hit = (path, wanted)
                    elif (path, last) in methods:
                        hit = (path, biggest(methods[(path, last)]))
                elif head in {"self", "this", "cls"} and "." in symbol.name and rest == last:
                    name = f"{symbol.name.rpartition('.')[0]}.{last}"
                    hit = (file.path, name) if file.symbol(name) else None
                elif not rest and file.symbol(head):
                    hit = (file.path, head)
                elif not rest and "." in symbol.name and file.symbol(f"{symbol.name.rpartition('.')[0]}.{head}"):
                    hit = (file.path, f"{symbol.name.rpartition('.')[0]}.{head}")
                if not hit and rest:       # like repo.save(): accept only one possible owner
                    options = [(p, biggest([s for s in methods[(p, last)] if "." in s.name or files[p].language == "Go"]))
                               for p in neighbours if (p, last) in methods]
                    options = [o for o in options if o[1]]
                    if len(options) > 1:   # an interface and its implementation: prefer real code
                        size = {o: (files[o[0]].symbol(o[1]).end - files[o[0]].symbol(o[1]).line) for o in options}
                        real = [o for o in options if size[o] > 0]
                        options = real if len(real) == 1 else []
                    hit = options[0] if options else None
                if hit and hit != (file.path, symbol.name) and hit not in symbol.targets:
                    symbol.targets.append(hit)
                    if hit[0] != file.path:
                        project.edges.setdefault((file.path, hit[0]), set()).add(hit[1])


def implementers(files):
    """Java and C#: maps an interface to the files with a class that implements it."""
    found = {}
    for file in files.values():
        if file.language in {"Java", "C#"} and not TEST_PATH.search(file.path):
            for parents in re.findall(r"\bclass\s+\w+[^{;]{0,80}?(?::|\bimplements\b)([^{]{1,300})\{", parse_braces.mask(file.text)):
                for name in re.findall(r"\w+", parents):
                    found.setdefault(name, []).append(file.path)
    return found


def link_http(project):
    """Joins a network call in the page to the route that answers it."""
    def shape(path):
        path = re.sub(r"^(https?://[^/]+|\{\}(?=/))", "", path)
        return ["*" if re.search(r"[{:<\[]", p) else p.lower() for p in path.strip("/").split("/")]

    for file in project.files.values():
        if file.layer == "tests":
            continue
        for call in file.http_calls:
            wanted = shape(call.path)
            for route in project.routes:
                have = shape(route.path)
                same = len(have) >= len(wanted) and all(
                    a == b or "*" in (a, b) for a, b in zip(reversed(have), reversed(wanted)))
                exact = len(have) == len(wanted) or call.path.startswith("{}")
                if same and exact and route.method in (call.method, "ANY") and route.file != file.path:
                    project.http_edges.setdefault((file.path, route.file), set()).add(f"{route.method} {route.path}")
                    break


def choose_layer(file, project) -> str:
    """Decides which part of the building a file belongs to."""
    if TEST_PATH.search(file.path):
        return "tests"
    if file.language == "Project file":
        return "shared"
    if any(r.file == file.path for r in project.routes):
        return "api"
    if file.language in UI_LANGUAGES or file.path.endswith((".jsx", ".tsx")):
        return "ui"
    if file.language == "SQL":
        return "data"
    folders = set(posixpath.dirname(file.path).lower().split("/"))
    if file.language in parse_braces.JS and (file.http_calls or folders & {"web", "frontend", "client", "public", "static", "wwwroot"}):
        return "ui"
    stem = posixpath.splitext(posixpath.basename(file.path))[0]
    tokens = [t.lower() for t in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", stem)]
    if stem.lower() in {"main", "app", "server", "program", "startup", "__main__", "manage", "cli"} and file.language not in parse_braces.JS:
        return "api"
    for layer in ("api", "logic", "data", "shared"):
        if set(tokens) & WORDS[layer]:
            return layer
    for part in reversed(posixpath.dirname(file.path).lower().split("/")):
        for layer, words in WORDS.items():
            if part in words:
                return layer
    if stem.lower() in {"main", "app", "server", "index"}:
        return "api" if file.packages & {"express", "fastify", "koa", "http", "@nestjs/core"} else "ui"
    return "logic"


def is_entry(file, project) -> bool:
    """True for the files where the program starts."""
    if file.layer == "tests":
        return False
    text = file.text
    if file.language == "Python":
        return bool(re.search(r"^if __name__\s*==|^\w+\s*=\s*(FastAPI|Flask|create_app)\(", text, re.M))
    if file.language == "Go":
        return bool(re.search(r"^func main\(", text, re.M))
    if file.language == "Java":
        return "static void main(" in text
    if file.language == "C#":
        return "static void Main(" in text or "WebApplication.CreateBuilder" in text
    if file.language in parse_braces.JS:
        return bool(re.search(r"\.listen\(|createRoot\(|ReactDOM\.render\(|createApp\(", text))
    return file.language == "HTML" and file.path.endswith("index.html")
