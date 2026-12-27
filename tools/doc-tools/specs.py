"""The specifications under docs/specs/: what each one declares, and the index
in docs/specs/README.md.

A specification is `docs/specs/<topic>.md`. It opens with

    # BOOST-M-SPEC-NNN：<title>

followed by a metadata table (`| 项 | 值 |`) declaring at least the keys in
REQUIRED, and its last `## ` section is the change log, whose newest (last) row
carries the version and date of the metadata table. Rules are list items that
open with a bold identifier (`- **M3** ...`), unique within one specification.

docs/specs/README.md states the conventions by hand; only the region between
INDEX_BEGIN and INDEX_END is generated from the specifications.

Only the standard library is used, and paths are handled with pathlib so the
tools behave the same on Windows.
"""

import re
from pathlib import Path, PurePosixPath

import records as rc

SPECS = "docs/specs"
SPEC_INDEX = "docs/specs/README.md"

INDEX_BEGIN = (
    "<!-- BEGIN SPEC INDEX: 由 tools/doc-tools/gen_index.py 生成，不要手工编辑 -->"
)
INDEX_END = "<!-- END SPEC INDEX -->"

REQUIRED = ("规范编号", "标题", "状态", "版本", "最后修改", "对应实现", "执行方")
OPTIONAL = ("相关设计记录", "使用文档")
RECORDS_KEY = "相关设计记录"

SPEC_ID = re.compile(r"^BOOST-M-SPEC-\d{3}$")
TITLE = re.compile(r"^# (BOOST-M-SPEC-\d{3})：(.+)$")
STATUS = re.compile(r"^(草案|评审中|已接受|已废弃（被 (BOOST-M-SPEC-\d{3}) 取代）)$")
VERSION = re.compile(r"^\d+\.\d+$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TOPIC = re.compile(r"^[a-z0-9][a-z0-9-]*\.md$")
RULE = re.compile(r"^\s*[-*]\s+\*\*([A-Z]{1,3}\d+)\*\*")
CELL_SPLIT = re.compile(r"(?<!\\)\|")
RECORD_PATH = re.compile(r"`(\.agents/docs/[^`]+\.md)`")


def _cells(line):
    """Cells of a markdown table row, or None if the line is not a row."""
    s = line.strip()
    if not (s.startswith("|") and s.endswith("|")) or len(s) < 2:
        return None
    return [c.strip() for c in CELL_SPLIT.split(s[1:-1])]


def _is_rule_row(cells):
    return all(re.fullmatch(r":?-{3,}:?", c) for c in cells)


def _outside_fences(lines):
    """Yield (line_number, line) for lines outside fenced code."""
    in_fence = False
    for n, line in enumerate(lines, start=1):
        if rc.FENCE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield n, line


def _table_at(lines, start):
    """Rows (header excluded) of the table whose header is lines[start]."""
    rows = []
    i = start + 1
    if i < len(lines) and (c := _cells(lines[i])) is not None and _is_rule_row(c):
        i += 1
    while i < len(lines):
        c = _cells(lines[i])
        if c is None:
            break
        rows.append((i + 1, c))
        i += 1
    return rows


class Spec:
    """One specification file under docs/specs/."""

    def __init__(self, root, rel):
        self.root = Path(root)
        self.rel = PurePosixPath(rel)
        self.text = rc.read_text(self.root / rel).replace("\r\n", "\n")
        self.lines = self.text.split("\n")
        self.errors = []
        self.heading_id = self.heading_title = ""
        self.meta = {}
        self.meta_lines = {}
        self.changelog = []
        self.rules = {}
        self._parse()

    @property
    def name(self):
        return self.rel.name

    @property
    def spec_id(self):
        return self.meta.get("规范编号", "")

    @property
    def title(self):
        return self.meta.get("标题", "")

    @property
    def status(self):
        return self.meta.get("状态", "")

    @property
    def version(self):
        return self.meta.get("版本", "")

    @property
    def modified(self):
        return self.meta.get("最后修改", "")

    def _parse(self):
        body = list(_outside_fences(self.lines))
        h1 = next(((n, l) for n, l in body if l.startswith("# ")), None)
        if h1 is None:
            self.errors.append(
                "a specification opens with '# BOOST-M-SPEC-NNN：<标题>'"
            )
            return
        m = TITLE.match(h1[1].strip())
        if not m:
            self.errors.append(
                f"line {h1[0]}: the title is '# BOOST-M-SPEC-NNN：<标题>' "
                "(full-width colon)"
            )
        else:
            self.heading_id, self.heading_title = m.group(1), m.group(2).strip()

        # The metadata table follows the title, separated by blank lines only.
        i = h1[0]
        while i < len(self.lines) and not self.lines[i].strip():
            i += 1
        head = _cells(self.lines[i]) if i < len(self.lines) else None
        if head != ["项", "值"]:
            self.errors.append(
                "the title is followed by the metadata table '| 项 | 值 |'"
            )
        else:
            for n, cells in _table_at(self.lines, i):
                if len(cells) != 2:
                    self.errors.append(f"line {n}: a metadata row has two cells")
                    continue
                key, value = cells
                if key in self.meta:
                    self.errors.append(f"line {n}: metadata key '{key}' repeats")
                self.meta[key] = value
                self.meta_lines[key] = n

        # Rules.
        for n, line in body:
            r = RULE.match(line)
            if r:
                rid = r.group(1)
                if rid in self.rules:
                    self.errors.append(
                        f"line {n}: rule {rid} repeats (first at line {self.rules[rid]})"
                    )
                else:
                    self.rules[rid] = n

        # The change log is the last `## ` section.
        h2 = [(n, l) for n, l in body if l.startswith("## ")]
        if not h2 or "变更记录" not in h2[-1][1]:
            self.errors.append("the last '## ' section is the change log (变更记录)")
            return
        start = h2[-1][0]
        for j in range(start, len(self.lines)):
            c = _cells(self.lines[j])
            if c is not None:
                if not c or c[0] != "版本":
                    self.errors.append(
                        f"line {j + 1}: the change log table opens with '| 版本 | 日期 |'"
                    )
                    return
                self.changelog = _table_at(self.lines, j)
                break
        if not self.changelog:
            self.errors.append("the change log has at least one row")


def spec_paths(root):
    """Every specification under docs/specs/ (the index excluded), sorted."""
    base = Path(root) / SPECS
    if not base.is_dir():
        return []
    return sorted(
        PurePosixPath(p.relative_to(root).as_posix())
        for p in base.glob("*.md")
        if p.name != "README.md"
    )


def collect(root=rc.ROOT):
    return [Spec(root, rel) for rel in spec_paths(root)]


def _escape(text):
    return text.replace("|", "\\|")


def render_index(specs):
    """The generated region of docs/specs/README.md, markers included."""
    out = [INDEX_BEGIN, ""]
    ordered = sorted(specs, key=lambda s: (s.spec_id or "~", s.name))
    if ordered:
        out += ["| 编号 | 标题 | 状态 | 版本 | 最后修改 |", "|---|---|---|---|---|"]
        for s in ordered:
            out.append(
                f"| [{s.spec_id or s.rel.stem}]({s.name}) | {_escape(s.title)} | "
                f"{_escape(s.status)} | {s.version} | {s.modified} |"
            )
    else:
        out.append("暂无规范。")
    out += ["", INDEX_END]
    return "\n".join(out)


def _split_index(text):
    """(before, region, after) around the markers, or None without them."""
    b = text.find(INDEX_BEGIN)
    e = text.find(INDEX_END)
    if b < 0 or e < b:
        return None
    e += len(INDEX_END)
    return text[:b], text[b:e], text[e:]


def index_state(root=rc.ROOT):
    """'missing' (no index or no markers), 'stale' or 'current'."""
    path = Path(root) / SPEC_INDEX
    if not path.is_file():
        return "missing"
    parts = _split_index(rc.read_text(path).replace("\r\n", "\n"))
    if parts is None:
        return "missing"
    return "current" if parts[1] == render_index(collect(root)) else "stale"


def write_index(root=rc.ROOT):
    """Rewrite the generated region; return False when there is no index."""
    path = Path(root) / SPEC_INDEX
    if not path.is_file():
        return False
    text = rc.read_text(path)
    crlf = "\r\n" in text
    parts = _split_index(text.replace("\r\n", "\n"))
    if parts is None:
        return False
    new = parts[0] + render_index(collect(root)) + parts[2]
    if crlf:
        new = new.replace("\n", "\r\n")
    if new != text:
        rc.write_text(path, new)
    return True


def is_cited_record_line(rel, line):
    """A spec's metadata row naming design records may cite .agents/."""
    rel = PurePosixPath(rel)
    return (
        rel.parent == PurePosixPath(SPECS)
        and rel.name != "README.md"
        and (c := _cells(line)) is not None
        and len(c) == 2
        and c[0] == RECORDS_KEY
    )


def check(root=rc.ROOT):
    """Errors in the specifications and their index, as 'where: message'."""
    root = Path(root)
    errors = []
    base = root / SPECS
    if not base.is_dir():
        return errors

    for p in sorted(base.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_dir():
            errors.append(f"{rel}: docs/specs/ holds files, not directories")
        elif p.suffix != ".md":
            errors.append(f"{rel}: only markdown belongs under docs/specs/")
        elif p.parent == base and p.name != "README.md" and not TOPIC.match(p.name):
            errors.append(f"{rel}: a specification is named <topic>.md (a-z 0-9 -)")

    specs = collect(root)
    ids = {}
    for s in specs:
        if s.spec_id:
            ids.setdefault(s.spec_id, []).append(s)

    for s in specs:
        where = s.rel.as_posix()

        def bad(msg, line=None, where=where):
            errors.append(f"{where}:{line}: {msg}" if line else f"{where}: {msg}")

        for e in s.errors:
            bad(e)
        if not s.meta:
            continue
        for key in REQUIRED:
            if not s.meta.get(key):
                bad(f"metadata lacks '{key}'")
        for key in s.meta:
            if key not in REQUIRED + OPTIONAL:
                bad(f"unknown metadata key '{key}'", s.meta_lines[key])

        if s.spec_id and not SPEC_ID.match(s.spec_id):
            bad("规范编号 is BOOST-M-SPEC-NNN", s.meta_lines["规范编号"])
        if s.spec_id and len(ids.get(s.spec_id, ())) > 1:
            others = ", ".join(o.name for o in ids[s.spec_id] if o is not s)
            bad(f"{s.spec_id} is also declared by {others}")
        if s.heading_id and s.spec_id and s.heading_id != s.spec_id:
            bad("the title's number differs from 规范编号")
        if s.heading_title and s.title and s.heading_title != s.title:
            bad("the title differs from 标题")

        if s.status:
            m = STATUS.match(s.status)
            if not m:
                bad(
                    "状态 is 草案 | 评审中 | 已接受 | 已废弃（被 BOOST-M-SPEC-NNN 取代）",
                    s.meta_lines["状态"],
                )
            elif m.group(2):
                if m.group(2) == s.spec_id:
                    bad("a specification cannot supersede itself", s.meta_lines["状态"])
                elif m.group(2) not in ids:
                    bad(
                        f"状态 names no specification: {m.group(2)}",
                        s.meta_lines["状态"],
                    )
        if s.version and not VERSION.match(s.version):
            bad("版本 is <major>.<minor>", s.meta_lines["版本"])
        if s.modified and not DATE.match(s.modified):
            bad("最后修改 is YYYY-MM-DD", s.meta_lines["最后修改"])

        cited = s.meta.get(RECORDS_KEY, "")
        for path in RECORD_PATH.findall(cited):
            if not (root / path).is_file():
                bad(f"相关设计记录 names no record: {path}", s.meta_lines[RECORDS_KEY])
        if cited and not RECORD_PATH.search(cited):
            bad(
                "相关设计记录 names records as `.agents/docs/<file>.md` code spans",
                s.meta_lines[RECORDS_KEY],
            )

        if s.changelog:
            line, last = s.changelog[-1]
            if len(last) < 2:
                bad("a change log row has at least version and date", line)
            else:
                if last[0] != s.version:
                    bad(
                        f"the newest change log row is {last[0]}, 版本 is {s.version}",
                        line,
                    )
                if last[1] != s.modified:
                    bad(
                        f"the newest change log row is dated {last[1]}, "
                        f"最后修改 is {s.modified}",
                        line,
                    )

    state = index_state(root)
    if state == "missing":
        errors.append(
            f"{SPEC_INDEX}: the index exists and holds the generated region markers"
        )
    elif state == "stale":
        errors.append(f"{SPEC_INDEX}: stale; run: python3 tools/doc-tools/gen_index.py")
    return errors
