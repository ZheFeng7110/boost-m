#!/usr/bin/env python3
"""Check that no module silently lost a name its importers could spell.

`gen_exports.py --check` proves that the committed export lists are what the
generator writes; it cannot see that a generator, policy or import change made
a name disappear. This check compares, per module, the names an importer can
reach: the module's own generated/exports/<lib>.inc plus those of every module
it `export import`s, transitively (read from src/<lib>.cppm). A pair (module,
name) reachable at a baseline and not in the working tree must be explained in
generated/meta/skipped.txt, the record of the export policy's decisions:

    <module> drop <name>              the policy drops the export
    <module> unreachable <name>       the policy's [[unreachable]] says why
    <module> skip-directive <ns> using <target>, ...
                                      explains <ns>::X while the module still
                                      reaches <target>::X: the spelling
                                      through the directive is all that went

An entry speaks for its own module only. A module that merely imported the
name is covered by the entry of the module it came from, but one that exported
the name itself, or that no longer imports a module which still has it, needs
its own entry (`flyweight drop X` does not explain why heap lost X).

Two baselines are compared: BASELINE below, so the losses already accounted
for stay accounted for, and --base (CI: the pull request's merge base or the
push's previous head), so a name added after BASELINE cannot be lost either.

Not seen: names declared in src/*.cppm itself, the signatures behind a name,
and the preprocessor condition of an export (a `#if` in an .inc counts as
exported; every guard has its own skipped.txt line).

Usage:
    python3 tools/ci/check_reachable.py [--base <revision>]
"""

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULE_PREFIX = "mcpplibs.mwrap.boost."
SKIPPED = "generated/meta/skipped.txt"

# main before #1 (Boost 1.92.0), the surface issue #2 was measured against.
# A Boost upgrade removes names upstream removed: move BASELINE to the last
# commit before the upgrade, declare what the upgrade removes, and move it to
# the upgrade's own commit afterwards, dropping the entries it made moot.
BASELINE = "99533232d06ea492303f10133d7609dffd53893c"

# {module: reason} of facades removed on purpose since BASELINE.
REMOVED_MODULES = {}


# ---------------------------------------------------------------------------
# reading a tree: the working tree (rev None) or a revision
# ---------------------------------------------------------------------------


def _git(*args, stdin=None):
    result = subprocess.run(
        ["git", *args], cwd=ROOT, input=stdin, capture_output=True, check=False
    )
    if result.returncode != 0:
        raise SystemExit(
            "git {} failed: {}".format(
                " ".join(args), result.stderr.decode("utf-8", "replace").strip()
            )
        )
    return result.stdout


def read_tree(rev):
    """{path: text} of the export lists and facades at a revision."""
    if rev is None:
        files = [
            *(ROOT / "generated" / "exports").glob("*.inc"),
            *(ROOT / "src").glob("*.cppm"),
        ]
        return {
            p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in files
        }
    listing = _git(
        "ls-tree", "-r", "--name-only", rev, "--", "generated/exports", "src"
    ).decode()
    paths = [
        p
        for p in listing.splitlines()
        if (p.startswith("generated/exports/") and p.endswith(".inc"))
        or (p.startswith("src/") and p.endswith(".cppm"))
    ]
    blob = _git(
        "cat-file", "--batch", stdin="".join(f"{rev}:{p}\n" for p in paths).encode()
    )
    out, pos = {}, 0
    for p in paths:
        eol = blob.index(b"\n", pos)
        size = int(blob[pos:eol].split()[2])
        out[p] = blob[eol + 1 : eol + 1 + size].decode("utf-8")
        pos = eol + 1 + size + 1
    return out


# ---------------------------------------------------------------------------
# the reachable surface
# ---------------------------------------------------------------------------

_NAMESPACE = re.compile(r"namespace\s+(?:inline\s+)?([\w:]+)\s*\{")
_USING = re.compile(r"(?:export\s+)?using\s+(?!namespace\b)([^;]+);")
_NS_ALIAS = re.compile(r"namespace\s+(\w+)\s*=")
_EXPORT_IMPORT = re.compile(r"^\s*export\s+import\s+([\w.]+)\s*;", re.MULTILINE)


def _last_segment(target):
    """`boost::a::b` -> b, `boost::operator==` -> operator==,
    `b = ::boost::c` -> b."""
    at = re.search(r"(?<!\w)operator(?!\w)", target)
    if at:
        return re.sub(r"\s+", " ", target[at.start() :]).strip()
    return target.split("=", 1)[0].strip().rsplit("::", 1)[-1]


def exported_names(text):
    """Qualified names an export list declares. The generator writes one
    declaration per line inside `export namespace a { namespace b {` blocks;
    `export {` is the global namespace."""
    names, scope = set(), None
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(("//", "#")):
            continue
        alias = _NS_ALIAS.match(s)
        if scope is None:
            opened = _NAMESPACE.findall(s)
            if opened:
                scope = "::".join(opened)
            elif s == "export {":
                scope = ""
            continue
        if not s.strip("}"):
            scope = None
            continue
        use = _USING.match(s)
        name = alias.group(1) if alias else _last_segment(use.group(1)) if use else None
        if name:
            names.add(scope + "::" + name if scope else name)
    return names


class Surface:
    """What importers reach at one tree.

    own[lib]      names lib's export list declares
    imports[lib]  modules lib `export import`s
    reach[lib]    own names of lib and of everything it imports"""

    def __init__(self, tree):
        self.own, self.imports = {}, {}
        for path, text in tree.items():
            stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            if path.endswith(".inc"):
                self.own[stem] = exported_names(text)
            else:
                body = text.partition("export module ")[2]
                self.imports[stem] = {
                    m[len(MODULE_PREFIX) :]
                    for m in _EXPORT_IMPORT.findall(body)
                    if m.startswith(MODULE_PREFIX)
                }
        self.reach = {}
        for lib in self.imports:
            names, seen, stack = set(), set(), [lib]
            while stack:
                x = stack.pop()
                if x in seen:
                    continue
                seen.add(x)
                names |= self.own.get(x, set())
                stack.extend(self.imports.get(x, ()))
            self.reach[lib] = names


# ---------------------------------------------------------------------------
# explanations (skipped.txt)
# ---------------------------------------------------------------------------


class Explanations:
    """The skipped.txt lines that can explain a lost name."""

    def __init__(self, text):
        self.names = {}  # (lib, name) -> action
        self.directives = {}  # lib -> {namespace: [target, ...]}
        for line in text.splitlines():
            if not line or line.startswith("#"):
                continue
            head = line.partition(" -- ")[0]
            lib, action, rest = head.split(" ", 2)
            if action in ("drop", "unreachable"):
                self.names[lib, rest] = action
            elif action == "skip-directive":
                ns, _, targets = rest.partition(" using ")
                self.directives.setdefault(lib, {})[ns] = [
                    t.strip() for t in targets.split(",") if t.strip()
                ]

    def explains(self, lib, name, surface):
        if (lib, name) in self.names:
            return True
        reach = surface.reach.get(lib, ())
        for ns, targets in self.directives.get(lib, {}).items():
            if not name.startswith(ns + "::"):
                continue
            rest = name[len(ns) + 2 :]
            if any(t + "::" + rest in reach for t in targets):
                return True
        return False

    def stale(self, surface):
        """`unreachable` entries the tree contradicts."""
        out = []
        for (lib, name), action in sorted(self.names.items()):
            if action != "unreachable":
                continue
            if lib not in surface.reach:
                out.append(f"{lib}: no such module")
            elif name in surface.reach[lib]:
                out.append(f"{lib} reaches {name}")
        return out


def unexplained(base, now, explanations, removed=()):
    """[(module, name, why)] of the losses nothing explains. `why` is ""
    when the module exported the name itself, else the import it came by."""
    out = []
    for lib in sorted(base.reach):
        if lib not in now.reach:
            if lib not in removed:
                out.append((lib, "", "the module is gone"))
            continue
        for name in sorted(base.reach[lib] - now.reach[lib]):
            # A name inherited only from imports that lost it too is reported
            # for (or explained by) those modules.
            why = None
            if name in base.own.get(lib, ()):
                why = ""
            else:
                for dep in sorted(base.imports[lib]):
                    if name not in base.reach.get(dep, ()):
                        continue
                    if dep not in now.reach:
                        why = f"came from {dep}, which is gone"
                    elif name in now.reach[dep]:
                        why = f"{dep} still has it but is no longer imported"
                    else:
                        continue
                    break
            if why is not None and not explanations.explains(lib, name, now):
                out.append((lib, name, why))
    return out


# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base", help="also compare with this revision")
    args = parser.parse_args()

    now = Surface(read_tree(None))
    explanations = Explanations((ROOT / SKIPPED).read_text(encoding="utf-8"))
    failed = False

    for rev in dict.fromkeys(r for r in (BASELINE, args.base) if r):
        known = subprocess.run(
            ["git", "cat-file", "-e", rev + "^{commit}"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
        if known.returncode != 0:
            print(
                f"error: baseline {rev} is not in this clone; fetch the full history",
                file=sys.stderr,
            )
            return 1
        base = Surface(read_tree(rev))
        lost = unexplained(base, now, explanations, REMOVED_MODULES)
        total = sum(
            len(base.reach[lib] - now.reach[lib])
            for lib in base.reach
            if lib in now.reach
        )
        print(
            f"{rev[:12]}: {len(base.reach)} modules, {total} (module, name) pairs no longer reachable, "
            f"{len(lost)} unexplained",
            flush=True,
        )
        for lib, name, why in lost:
            failed = True
            print(
                "  lost: {}{}{}".format(
                    lib, " " + name if name else "", f" ({why})" if why else ""
                ),
                file=sys.stderr,
            )

    for problem in explanations.stale(now):
        failed = True
        print("  stale unreachable entry: " + problem, file=sys.stderr)

    if failed:
        print(
            "\ncheck_reachable: restore each lost name, or declare it in "
            "tools/export_policy.toml ([[unreachable]], with the reason) "
            "and regenerate; delete stale entries",
            file=sys.stderr,
        )
        return 1
    print("check_reachable: every lost name is explained in " + SKIPPED)
    return 0


if __name__ == "__main__":
    sys.exit(main())
