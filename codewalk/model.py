"""The shapes of data shared by every step of the pipeline."""
from dataclasses import dataclass, field


@dataclass
class Symbol:
    """One function, method, class or type found in a file."""

    name: str                 # "save" or "OrderRepo.save"
    kind: str                 # "function", "class" or "handler"
    line: int
    end: int
    signature: str = ""
    doc: str = ""
    calls: list = field(default_factory=list)     # names as written, in order
    errors: list = field(default_factory=list)    # errors it can raise
    targets: list = field(default_factory=list)   # resolved (path, symbol name)


@dataclass
class Route:
    """One web address the project answers."""

    method: str
    path: str
    file: str
    handler: str


@dataclass
class HttpCall:
    """A place in the code that calls a web address."""

    method: str
    path: str
    line: int


@dataclass
class SourceFile:
    path: str
    language: str
    text: str
    doc: str = ""
    symbols: list = field(default_factory=list)
    imports: dict = field(default_factory=dict)   # local name -> (path, symbol or None)
    packages: set = field(default_factory=set)    # outside packages it imports
    http_calls: list = field(default_factory=list)
    layer: str = "logic"
    is_entry: bool = False
    parse_failed: bool = False

    @property
    def lines(self) -> int:
        return self.text.count("\n") + (not self.text.endswith("\n") and bool(self.text))

    def symbol(self, name):
        return next((s for s in self.symbols if s.name == name), None)


@dataclass
class Project:
    name: str
    files: dict                                   # path -> SourceFile
    routes: list = field(default_factory=list)
    edges: dict = field(default_factory=dict)     # (from path, to path) -> set of names used
    http_edges: dict = field(default_factory=dict)
    skipped: list = field(default_factory=list)   # reasons, shown in the guide
