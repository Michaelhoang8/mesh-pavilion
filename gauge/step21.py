"""A small reader for STEP files (ISO 10303-21), the format CAD programs use to swap parts.

Every record looks like `#12=PLANE('name',#34);` or, when one thing is several types at once,
`#12=(TYPE_A(...)TYPE_B(...));`. This reads all of them into plain Python values and lets you
walk the links in both directions, which is where the meaning lives.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

TOKEN = re.compile(
    r"""\s*(?:
      (?P<text>'(?:[^']|'')*')|(?P<ref>\#\d+)|(?P<enum>\.[A-Z0-9_]+\.)|
      (?P<number>[+-]?\d+(?:\.\d*)?(?:E[+-]?\d+)?)|(?P<type>[A-Z][A-Z0-9_]*)|(?P<mark>[(),$*])
    )""",
    re.VERBOSE,
)


class Ref(int):
    """A link to another record."""


@dataclass
class Record:
    id: int
    parts: dict[str, list]  # type name -> its arguments

    def __contains__(self, kind: str) -> bool:
        return kind in self.parts

    @property
    def kind(self) -> str:
        return next(iter(self.parts))

    @property
    def args(self) -> list:
        return self.parts[self.kind]


@dataclass
class Model:
    records: dict[int, Record]
    users: dict[int, list[int]] = field(default_factory=lambda: defaultdict(list))

    def __getitem__(self, ref: int) -> Record:
        return self.records[int(ref)]

    def of(self, kind: str) -> list[Record]:
        return [r for r in self.records.values() if kind in r.parts]

    def using(self, ref: int, kind: str | None = None) -> list[Record]:
        found = (self.records[i] for i in dict.fromkeys(self.users[int(ref)]))
        return [r for r in found if kind is None or kind in r.parts]


def refs(value) -> list[Ref]:
    if isinstance(value, Ref):
        return [value]
    if isinstance(value, (list, tuple)):
        return [r for v in value for r in refs(v)]
    return []


def _statements(text: str):
    """Split on semicolons that are not inside quoted text."""
    start, quoted = 0, False
    for m in re.finditer(r"[';]", text):
        if m[0] == "'":
            quoted = not quoted
        elif not quoted:
            yield text[start : m.start()]
            start = m.end()


def _tokens(text: str):
    at = 0
    while at < len(text):
        m = TOKEN.match(text, at)
        if not m:
            if text[at:].strip():
                raise ValueError(f"cannot read: {text[at : at + 40]!r}")
            return
        at = m.end()
        yield m.lastgroup, m[m.lastgroup]


def _parse(tokens: list[tuple[str, str]]) -> dict[str, list]:
    at = 0

    def value():
        nonlocal at
        kind, text = tokens[at]
        at += 1
        if kind == "text":
            return text[1:-1].replace("''", "'")
        if kind == "ref":
            return Ref(text[1:])
        if kind == "enum":
            return text
        if kind == "number":
            return float(text) if re.search(r"[.E]", text) else int(text)
        if kind == "type":
            return (text, arguments())  # a value labelled with its type, e.g. LENGTH_MEASURE(0.5)
        if text == "(":
            at -= 1
            return arguments()
        return None  # $ is "not given", * is "worked out from elsewhere"

    def arguments() -> list:
        nonlocal at
        if tokens[at][1] != "(":
            raise ValueError("expected (")
        at += 1
        out = []
        while tokens[at][1] != ")":
            if tokens[at][1] == ",":
                at += 1
                continue
            out.append(value())
        at += 1
        return out

    parts: dict[str, list] = {}
    if tokens[0][0] == "type":
        at = 1
        parts[tokens[0][1]] = arguments()
    else:
        at = 1
        while tokens[at][1] != ")":
            name = tokens[at][1]
            at += 1
            parts[name] = arguments()
    return parts


def read(path: Path | str) -> Model:
    text = Path(path).read_text(encoding="latin-1")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.DOTALL)
    records = {}
    for section in re.findall(r"\bDATA\s*(?:\([^;]*\))?\s*;(.*?)ENDSEC\s*;", text, re.DOTALL):
        for statement in _statements(section):
            m = re.match(r"\s*#(\d+)\s*=\s*(.*)\Z", statement, re.DOTALL)
            if m:
                records[int(m[1])] = Record(int(m[1]), _parse(list(_tokens(m[2]))))
    model = Model(records)
    for r in records.values():
        for target in refs(list(r.parts.values())):
            model.users[int(target)].append(r.id)
    return model
