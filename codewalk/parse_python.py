"""Reads Python files with Python's own parser. The code is never run."""
import ast

from codewalk.model import HttpCall, Route, Symbol

METHODS = {"get", "post", "put", "patch", "delete"}


def dotted(node) -> str:
    """Turns the syntax for a.b.c into the text "a.b.c"."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        return ".".join([node.id, *reversed(parts)])
    return ".".join(["?", *reversed(parts)]) if parts else ""


def text_of(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def keyword(call, name):
    return next((k.value for k in call.keywords if k.arg == name), None)


def signature(node) -> str:
    returns = f" -> {ast.unparse(node.returns)}" if node.returns else ""
    return f"{node.name}({ast.unparse(node.args)}){returns}"


def first_paragraph(doc) -> str:
    return " ".join((doc or "").strip().split("\n\n")[0].split())


def read_function(node, prefix=""):
    symbol = Symbol(
        prefix + node.name, "function", node.lineno, node.end_lineno,
        signature(node), first_paragraph(ast.get_docstring(node)),
    )
    found = []
    for inner in ast.walk(node):
        if isinstance(inner, ast.Call):
            found.append((inner.lineno, inner.col_offset, dotted(inner.func)))
            if dotted(inner.func).split(".")[-1] == "Depends" and inner.args:
                found.append((inner.lineno, inner.col_offset + 1, dotted(inner.args[0])))
        elif isinstance(inner, ast.Raise) and inner.exc:
            exc = inner.exc
            name = dotted(exc.func if isinstance(exc, ast.Call) else exc)
            detail = next((t for t in map(text_of, exc.args) if t), "") if isinstance(exc, ast.Call) else ""
            if name:
                symbol.errors.append(f"{name}: {detail}" if detail else name)
    symbol.calls = list(dict.fromkeys(name for *_, name in sorted(found) if name))
    return symbol


def parse(file, resolve):
    """Fills in the file. Returns (routes, routers, mounts) for joining URLs later.

    `resolve(module, level)` returns the project path for a module, or None.
    """
    try:
        tree = ast.parse(file.text)
    except (SyntaxError, ValueError, RecursionError):
        file.parse_failed = True
        return [], {}, []
    file.doc = first_paragraph(ast.get_docstring(tree))
    routes, routers, mounts = [], {}, []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for name in node.names:
                path = resolve(name.name, 0)
                if path:
                    file.imports[name.asname or name.name] = (path, None)
                else:
                    file.packages.add(name.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            home = resolve(module, node.level)
            for name in node.names:
                inner = resolve(f"{module}.{name.name}".strip("."), node.level)
                if inner:
                    file.imports[name.asname or name.name] = (inner, None)
                elif home:
                    file.imports[name.asname or name.name] = (home, name.name)
            if not home and not node.level and module and not any(
                resolve(f"{module}.{n.name}", 0) for n in node.names
            ):
                file.packages.add(module.split(".")[0])
        elif isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            kind = dotted(node.value.func).split(".")[-1]
            if kind in {"APIRouter", "Blueprint", "FastAPI", "Flask"}:
                prefix = keyword(node.value, "prefix") or keyword(node.value, "url_prefix")
                for target in node.targets:
                    routers[dotted(target)] = text_of(prefix) or ""
        elif isinstance(node, ast.Call):
            name = dotted(node.func)
            last = name.split(".")[-1]
            if last in {"include_router", "register_blueprint"} and node.args:
                prefix = keyword(node, "prefix") or keyword(node, "url_prefix")
                mounts.append((dotted(node.args[0]), text_of(prefix) or ""))
            elif name.split(".")[0] in {"requests", "httpx"} and last in METHODS and node.args:
                address = text_of(node.args[0])
                if address:
                    file.http_calls.append(HttpCall(last.upper(), address, node.lineno))

    def visit(body, prefix=""):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbol = read_function(node, prefix)
                file.symbols.append(symbol)
                for decorator in node.decorator_list:
                    read_route(decorator, symbol.name)
            elif isinstance(node, ast.ClassDef):
                bases = ", ".join(ast.unparse(b) for b in node.bases)
                file.symbols.append(Symbol(
                    prefix + node.name, "class", node.lineno, node.end_lineno,
                    f"class {node.name}({bases})" if bases else f"class {node.name}",
                    first_paragraph(ast.get_docstring(node)),
                ))
                visit(node.body, f"{prefix}{node.name}.")
            elif isinstance(node, (ast.If, ast.Try)):
                visit(node.body, prefix)

    def read_route(decorator, handler):
        if not isinstance(decorator, ast.Call):
            return
        name = dotted(decorator.func)
        owner, _, verb = name.rpartition(".")
        path = text_of(decorator.args[0]) if decorator.args else text_of(keyword(decorator, "path"))
        if not owner or path is None:
            return
        if verb in METHODS:
            routes.append((owner, Route(verb.upper(), path, file.path, handler)))
        elif verb == "route":
            listed = keyword(decorator, "methods")
            verbs = [text_of(e) for e in listed.elts] if isinstance(listed, (ast.List, ast.Tuple)) else ["GET"]
            routes.extend((owner, Route(v.upper(), path, file.path, handler)) for v in verbs if v)

    visit(tree.body)
    return routes, routers, mounts
