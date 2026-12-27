"""Reads languages that group code with { braces }: JavaScript, TypeScript, Java, C#, Go, PHP.

This uses patterns, not a full parser. It finds the usual ways to write functions,
classes and routes, and it can miss unusual ones. The guide says so.
"""
import re

from codewalk.model import HttpCall, Route, Symbol

JS = {"JavaScript", "TypeScript", "Vue", "Svelte"}
SUPPORTED = JS | {"Java", "C#", "Go", "PHP"}
NOT_FUNCTIONS = {
    "if", "for", "while", "switch", "catch", "return", "function", "new", "using", "lock",
    "foreach", "await", "typeof", "super", "constructor", "nameof", "sizeof", "throw", "else",
    "func", "make", "len", "append", "require", "import", "fn", "array", "isset", "match",
}
JS_FUNCTIONS = [
    re.compile(r"^[ \t]*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s+(\w+)\s*(?:<[^>\n]{0,80}>)?\(", re.M),
    re.compile(r"^(?:export\s+)?(?:const|let|var)\s+(\w+)\s*(?::[^=\n]{0,120})?=\s*(?:async\s*)?(?:\([^)]{0,400}\)|\w+)\s*(?::[^=\n]{0,120})?=>", re.M),
    re.compile(r"^[ \t]+(?:(?:async|static|public|private|protected|get|set)\s+){0,3}(\w+)\s*\([^)\n]{0,300}\)\s*(?::[^{\n]{0,120})?\{", re.M),
]
TYPED_FUNCTION = re.compile(
    r"^[ \t]*(?:\[[^\]\n]{0,200}\][ \t]*)?(?:(?:public|private|protected|internal|static|async|override|virtual|final|abstract|synchronized)\s+)+"
    r"(?:<[^>\n]{0,60}>\s*)?(?:[\w<>\[\],.?]+(?:[ \t]*,[ \t]*[\w<>\[\].?]+)*\s+)?(\w+)\s*\(", re.M)
FUNCTIONS = {
    "Java": [TYPED_FUNCTION], "C#": [TYPED_FUNCTION],
    "Go": [re.compile(r"^func\s+(?:\([^)\n]{0,100}\)\s*)?(\w+)\s*(?:\[[^\]\n]{0,80}\])?\(", re.M)],
    "PHP": [re.compile(r"^[ \t]*(?:(?:public|private|protected|static|final|abstract)\s+)*function\s+(\w+)\s*\(", re.M)],
}
TYPES = re.compile(r"^[ \t]*(?:export\s+)?(?:default\s+)?(?:(?:public|private|protected|internal|static|final|abstract|sealed|partial)\s+)*(class|interface|record|enum|struct)\s+(\w+)", re.M)
GO_TYPES = re.compile(r"^type\s+(\w+)\s+(struct|interface)\b", re.M)
CALL = re.compile(r"\b((?:\w+\s*\??\.\s*)*\w+)\s*(?:<[\w, ]{1,60}>)?\(")
LITERAL = re.compile(r"""(["'`])((?:https?://[^/"'`\s]+|\$\{[^}]+\})?/[^"'`\s]*)\1""")

EXPRESS = re.compile(r"\b(\w*(?:app|router|server|api)\w*)\.(get|post|put|patch|delete)\(\s*([\"'`])(/[^\"'`]*)\3\s*,", re.I)
EXPRESS_USE = re.compile(r"\b\w+\.use\(\s*([\"'`])(/[^\"'`]*)\1\s*,[^;\n]*?(\w+)\s*\)")
MINIMAL_API = re.compile(r"\b\w+\.Map(Get|Post|Put|Patch|Delete)\(\s*\"([^\"]+)\"\s*,")
GIN = re.compile(r"\b\w+\.(GET|POST|PUT|PATCH|DELETE)\(\s*\"([^\"]+)\"\s*,")
GO_HANDLE = re.compile(r"\bHandleFunc\(\s*\"(?:(GET|POST|PUT|PATCH|DELETE) )?([^\"]+)\"\s*,\s*([\w.]+)")
SPRING = re.compile(r"@(Get|Post|Put|Patch|Delete)Mapping\b(?:\(\s*(?:(?:value|path)\s*=\s*)?\{?\"([^\"]*)\")?")
ASPNET = re.compile(r"\[Http(Get|Post|Put|Patch|Delete)(?:\(\"([^\"]*)\"[^)\]]*\))?")
CLASS_PREFIX = re.compile(r"(?:@RequestMapping\(\s*(?:(?:value|path)\s*=\s*)?\{?|\[Route\()\"([^\"]*)\"")


def mask(text: str) -> str:
    """Blanks out comments and strings, keeping every position the same."""
    out, i, n = list(text), 0, len(text)

    def blank(start, end):
        for k in range(start, min(end, n)):
            if out[k] != "\n":
                out[k] = " "

    while i < n:
        two = text[i:i + 2]
        if two == "//" :
            end = text.find("\n", i)
            end = n if end < 0 else end
            blank(i, end)
            i = end
        elif two == "/*":
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            blank(i, end)
            i = end
        elif text[i] in "\"'`":
            quote, k = text[i], i + 1
            while k < n and text[k] != quote and (quote == "`" or text[k] != "\n"):
                k += 2 if text[k] == "\\" else 1
            blank(i + 1, k)
            i = k + 1
        else:
            i += 1
    return "".join(out)


def closing(masked: str, start: int, pair="{}") -> int:
    """Finds the bracket that closes the one at `start`."""
    depth = 0
    for i in range(start, len(masked)):
        if masked[i] == pair[0]:
            depth += 1
        elif masked[i] == pair[1]:
            depth -= 1
            if depth == 0:
                return i
    return len(masked) - 1


def body_end(masked: str, after_name: int) -> int:
    """Finds where a function ends, starting from its name."""
    paren = masked.find("(", after_name - 1)
    after = closing(masked, paren, "()") if paren >= 0 else after_name
    brace, semicolon = masked.find("{", after), masked.find(";", after)
    if brace < 0 or 0 <= semicolon < brace:
        return semicolon if semicolon >= 0 else len(masked) - 1
    return closing(masked, brace)


def comment_above(lines: list, line: int) -> str:
    """Returns the comment directly above a line, skipping annotations."""
    found, i, inside = [], line - 2, False
    while i >= 0:
        s = lines[i].strip()
        if inside or s.endswith("*/") or s.startswith(("//", "*", "/*")):
            inside = (inside or s.endswith("*/")) and "/*" not in s
            found.append(s)
        elif not s.startswith(("@", "[")):
            break
        i -= 1
    return clean_comment(reversed(found))


def clean_comment(lines) -> str:
    words = []
    for s in lines:
        s = re.sub(r"^\s*(/\*\*?|\*/|\*|///?)|\*/\s*$", "", s).strip()
        s = re.sub(r"</?\w+[^>]{0,80}>", "", s).strip()
        if s.startswith("@"):
            break
        if s and not s.startswith(("eslint", "ts-", "prettier")):
            words.append(s)
    return " ".join(words)


def file_comment(text: str) -> str:
    """Returns the comment at the very top of a file, unless it is a licence."""
    lines = []
    for line in text.lstrip().split("\n")[:15]:
        s = line.strip()
        if not s.startswith(("//", "/*", "*")):
            break
        lines.append(s)
    comment = clean_comment(lines)
    return "" if re.search(r"copyright|licen[sc]e", comment, re.I) else comment


def parse(file):
    """Fills in the file. Returns (routes, mounts); imports are resolved later."""
    text, language = file.text, file.language
    if language in {"Vue", "Svelte"}:
        text = re.sub(r"(?s)\A.*?(?=<script)|(?<=</script>).*", lambda m: re.sub(r"[^\n]", " ", m.group()), text)
    masked = mask(text)
    lines = text.split("\n")
    file.doc = file_comment(text)

    def line_at(position):
        return text.count("\n", 0, position) + 1

    types = [(m.start(), m.group(2), body_end_of_type(masked, m.end()), m.group(1)) for m in TYPES.finditer(masked)]
    if language == "Go":
        types = [(m.start(), m.group(1), body_end_of_type(masked, m.end()), m.group(2)) for m in GO_TYPES.finditer(masked)]
    for start, name, end, kind in types:
        start += len(masked[start:]) - len(masked[start:].lstrip())
        line = line_at(start)
        file.symbols.append(Symbol(name, "class", line, line_at(end), f"{kind} {name}", comment_above(lines, line)))

    spans, seen = [], set()
    for pattern in JS_FUNCTIONS if language in JS else FUNCTIONS[language]:
        for m in pattern.finditer(masked):
            name = m.group(1)
            if name in NOT_FUNCTIONS or m.start(1) in seen or any(name == t[1] for t in types):
                continue
            seen.add(m.start(1))
            if pattern is JS_FUNCTIONS[1]:
                rest = masked[m.end():]
                block = rest.lstrip().startswith("{")
                stop = rest.find("\n\n")
                end = closing(masked, m.end() + rest.index("{")) if block else (m.end() + stop if stop >= 0 else len(masked) - 1)
            else:
                end = body_end(masked, m.end())
            owner = next((t[1] for t in types if t[0] < m.start(1) < t[2]), None)
            if pattern is JS_FUNCTIONS[2] and not owner:
                continue
            spans.append((m.start(1), end, f"{owner}.{name}" if owner and language != "Go" else name))

    routes, mounts = read_routes(text, masked, language, spans, types, file.path)
    for start, end, name in sorted(spans):
        line = line_at(start)
        calls = [re.sub(r"[\s?]", "", c.group(1)) for c in CALL.finditer(masked, start + 1, end + 1)]
        calls = [c for c in dict.fromkeys(calls) if c.split(".")[-1] not in NOT_FUNCTIONS and c != name.split(".")[-1]]
        head = " ".join(text[text.rfind("\n", 0, start) + 1:text.find("\n", start)].split()).rstrip("{ ")
        kind = "handler" if " " in name else "function"
        file.symbols.append(Symbol(name, kind, line, line_at(end), head, comment_above(lines, line), calls))
    file.symbols.sort(key=lambda s: (s.line, -s.end))

    if language in JS:
        read_http_calls(file, text, masked, line_at)
    return routes, mounts


def body_end_of_type(masked, position):
    brace, semicolon = masked.find("{", position), masked.find(";", position)
    if brace < 0 or 0 <= semicolon < brace:
        return semicolon if semicolon >= 0 else len(masked) - 1
    return closing(masked, brace)


def read_routes(text, masked, language, spans, types, path):
    routes, mounts = [], []

    def inline(match, verb, address):
        """A route whose code is written in place, or that names its handler."""
        open_paren = masked.index("(", match.start())
        close = closing(masked, open_paren, "()")
        arguments = masked[match.end():close]
        named = re.search(r"([\w.]+)\s*$", arguments)
        if named and "=>" not in arguments and "function" not in arguments and "func(" not in arguments:
            handler = named.group(1).split(".")[-1]
        else:
            handler = f"{verb} {address}"
            spans.append((match.start(), close, handler))
        routes.append((None, Route(verb, address, path, handler)))

    if language in JS:
        for m in EXPRESS.finditer(text):
            if masked[m.start()].strip():
                inline(m, m.group(2).upper(), m.group(4))
        mounts = [(m.group(3), m.group(2)) for m in EXPRESS_USE.finditer(text) if masked[m.start()].strip()]
    elif language == "Go":
        for m in GIN.finditer(text):
            inline(m, m.group(1), m.group(2))
        for m in GO_HANDLE.finditer(text):
            routes.append((None, Route(m.group(1) or "ANY", m.group(2), path, m.group(3).split(".")[-1])))
    elif language in {"Java", "C#"}:
        for m in MINIMAL_API.finditer(text) if language == "C#" else ():
            inline(m, m.group(1).upper(), m.group(2))
        pattern = SPRING if language == "Java" else ASPNET
        for m in pattern.finditer(text):
            if not masked[m.start()].strip():
                continue
            target = min((s for s in spans if s[0] > m.start()), default=None)
            if not target:
                continue
            owner = next((t for t in types if t[0] < m.start() < t[2]), None)
            prefix = ""
            if owner:
                before = max((t[2] for t in types if t[2] < owner[0]), default=0)
                found = CLASS_PREFIX.findall(text[before:owner[0] + 1])
                prefix = found[-1] if found else ""
                prefix = prefix.replace("[controller]", re.sub(r"Controller$", "", owner[1]))
                prefix = prefix.replace("[action]", target[2].split(".")[-1])
            address = "/" + "/".join(p.strip("/") for p in (prefix, m.group(2) or "") if p.strip("/"))
            routes.append((None, Route(m.group(1).upper(), address, path, target[2])))
    return routes, mounts


def read_http_calls(file, text, masked, line_at):
    """Finds addresses such as fetch(`/api/users/${id}`) and the method they use."""
    for m in LITERAL.finditer(text):
        if not masked[m.start()].strip():
            continue
        before = masked[max(0, m.start() - 60):m.start()]
        called = re.search(r"([\w.$]+)\s*(?:<[^>\n]{0,60}>)?\(\s*$", before)
        if not called:
            continue
        name = called.group(1)
        verb = name.split(".")[-1].lower()
        if verb in {"get", "post", "put", "patch", "delete"}:
            if re.search(r"^(\w*(app|router|server))\.", name, re.I):
                continue
            method = verb.upper()
        elif verb in {"fetch", "axios", "request", "ajax", "fetchjson"}:
            close = closing(masked, m.start() - len(before) + called.end() - 1, "()")
            stated = re.search(r"method\s*:\s*[\"'`](\w+)", text[m.end():close])
            method = stated.group(1).upper() if stated else "GET"
        else:
            continue
        address = re.sub(r"\$\{[^}]*\}", "{}", m.group(2)).split("?")[0]
        file.http_calls.append(HttpCall(method, address, line_at(m.start())))


JS_IMPORT = re.compile(
    r"""(?:import|export)\s+(?:type\s+)?([\w$*{}\s,]{1,2000}?)\s+from\s*["']([^"'\n]+)["']"""
    r"""|(?:const|let|var)\s+([\w${}\s,:]{1,500}?)\s*=\s*require\(\s*["']([^"'\n]+)["']\s*\)"""
    r"""|(?:import|require)\s*\(?\s*["']([^"'\n]+)["']""")


def js_imports(text):
    """Yields (module, {local name: exported name, or None for the whole module})."""
    for m in JS_IMPORT.finditer(text):
        clause, module = (m.group(1) or m.group(3) or ""), (m.group(2) or m.group(4) or m.group(5))
        names = {}
        inside = re.search(r"\{([^}]*)\}", clause)
        if inside:
            for part in inside.group(1).split(","):
                bits = re.split(r"\s+as\s+|\s*:\s*", part.replace("type ", "").strip())
                if bits[0]:
                    names[bits[-1]] = bits[0]
        for name in re.sub(r"\{[^}]*\}", "", clause).replace("* as", "").split(","):
            if re.fullmatch(r"[\w$]+", name.strip()):
                names[name.strip()] = None
        yield module, names
