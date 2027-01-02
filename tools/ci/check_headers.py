#!/usr/bin/env python3
"""Check public include directory boundaries and header hygiene.

Verifies two layers (inspired by mcpplibs/mwrap's tools/check_headers.py):

1. Manifest & public include tree (always runs, no build required):
   - Every ``private_include_dirs`` entry in ``mcpp.toml`` is also listed in
     ``include_dirs``, and every listed directory exists under the repository.
   - Internal source directories (such as ``upstream/boost/libs/...``, ``src/``,
     or ``port/`` outside ``port/include``) never leak into effective public
     ``include_dirs`` (i.e. ``include_dirs`` minus ``private_include_dirs``).
   - No header under an effective public include directory shadows a C, C++,
     POSIX, or OS system header, violates namespace hygiene, or collides
     (case-insensitively) across public include directories.

2. Compile database (optional ``--compile-commands <path>`` after a build):
   - Reads ``compile_commands.json`` (file or project directory with
     ``target/*/*/compile_commands.json``).
   - Ensures no consumer TU outside this package receives any of this package's
     ``private_include_dirs`` via ``-I`` or ``-isystem``.
   - Ensures ``-isystem`` directories of dependencies do not shadow standard or
     system headers or collide across packages.

Usage:
    python3 tools/ci/check_headers.py
    python3 tools/ci/check_headers.py --compile-commands examples
"""

from __future__ import annotations

import argparse
import json
import shlex
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# C, C++, POSIX, and common OS headers: compared case-insensitively because
# macOS and Windows filesystems look headers up without case.
STANDARD = frozenset(
    [
        "algorithm",
        "any",
        "array",
        "atomic",
        "barrier",
        "bit",
        "bitset",
        "charconv",
        "chrono",
        "codecvt",
        "compare",
        "complex",
        "concepts",
        "condition_variable",
        "coroutine",
        "deque",
        "exception",
        "execution",
        "expected",
        "filesystem",
        "flat_map",
        "flat_set",
        "format",
        "forward_list",
        "fstream",
        "functional",
        "future",
        "generator",
        "initializer_list",
        "iomanip",
        "ios",
        "iosfwd",
        "iostream",
        "istream",
        "iterator",
        "latch",
        "limits",
        "list",
        "locale",
        "map",
        "mdspan",
        "memory",
        "memory_resource",
        "mutex",
        "new",
        "numbers",
        "numeric",
        "optional",
        "ostream",
        "print",
        "queue",
        "random",
        "ranges",
        "ratio",
        "regex",
        "scoped_allocator",
        "semaphore",
        "set",
        "shared_mutex",
        "source_location",
        "span",
        "spanstream",
        "sstream",
        "stack",
        "stacktrace",
        "stdexcept",
        "stdfloat",
        "stop_token",
        "streambuf",
        "string",
        "string_view",
        "strstream",
        "syncstream",
        "system_error",
        "thread",
        "tuple",
        "type_traits",
        "typeindex",
        "typeinfo",
        "unordered_map",
        "unordered_set",
        "utility",
        "valarray",
        "variant",
        "vector",
        "version",
        "cassert",
        "cctype",
        "cerrno",
        "cfenv",
        "cfloat",
        "cinttypes",
        "climits",
        "clocale",
        "cmath",
        "csetjmp",
        "csignal",
        "cstdarg",
        "cstddef",
        "cstdint",
        "cstdio",
        "cstdlib",
        "cstring",
        "ctime",
        "cuchar",
        "cwchar",
        "cwctype",
        "assert.h",
        "complex.h",
        "ctype.h",
        "errno.h",
        "fenv.h",
        "float.h",
        "inttypes.h",
        "iso646.h",
        "limits.h",
        "locale.h",
        "math.h",
        "setjmp.h",
        "signal.h",
        "stdalign.h",
        "stdarg.h",
        "stdatomic.h",
        "stdbit.h",
        "stdbool.h",
        "stdckdint.h",
        "stddef.h",
        "stdint.h",
        "stdio.h",
        "stdlib.h",
        "stdnoreturn.h",
        "string.h",
        "tgmath.h",
        "threads.h",
        "time.h",
        "uchar.h",
        "wchar.h",
        "wctype.h",
        "aio.h",
        "cpio.h",
        "dirent.h",
        "dlfcn.h",
        "fcntl.h",
        "fmtmsg.h",
        "fnmatch.h",
        "ftw.h",
        "glob.h",
        "grp.h",
        "iconv.h",
        "langinfo.h",
        "libgen.h",
        "monetary.h",
        "mqueue.h",
        "ndbm.h",
        "netdb.h",
        "nl_types.h",
        "poll.h",
        "pthread.h",
        "pwd.h",
        "regex.h",
        "sched.h",
        "search.h",
        "semaphore.h",
        "spawn.h",
        "strings.h",
        "syslog.h",
        "tar.h",
        "termios.h",
        "trace.h",
        "ulimit.h",
        "unistd.h",
        "utime.h",
        "utmpx.h",
        "wordexp.h",
        "alloca.h",
        "argp.h",
        "byteswap.h",
        "elf.h",
        "endian.h",
        "err.h",
        "error.h",
        "features.h",
        "getopt.h",
        "libintl.h",
        "malloc.h",
        "memory.h",
        "paths.h",
        "conio.h",
        "direct.h",
        "intrin.h",
        "io.h",
        "process.h",
        "windows.h",
        "winerror.h",
        "winsock.h",
        "winsock2.h",
        "ws2tcpip.h",
    ]
)

# Top-level directories belonging to the C library or OS kernel.
SYSTEM_DIRECTORIES = ("sys/", "linux/", "asm/", "asm-generic/", "bits/")

HEADER_SUFFIXES = frozenset(
    {".h", ".hpp", ".hxx", ".hh", ".ipp", ".inl", ".inc", ".tcc"}
)

# Directories that are internal implementation trees and must never be exported
# in effective public include_dirs.
INTERNAL_PREFIXES = (
    "upstream/boost/libs/",
    "upstream/boost/libs",
    "src/",
    "src",
    "generated/",
    "generated",
    "tests/",
    "tests",
)

# Expected top-level header namespace prefixes for known public include dirs.
# For `upstream/boost`, Boost's vendored layout places `libs/` and `tools/`
# alongside `boost/`; those are not public header roots and are handled below.
PUBLIC_ALLOWED_TOP_DIRS: dict[str, frozenset[str]] = {
    "port/include": frozenset({"mwrap"}),
    "upstream/boost": frozenset({"boost", "libs", "tools"}),
}

# Non-header subdirectories inside `upstream/boost` that are part of the
# vendored upstream tree rather than consumer-facing header namespaces.
UPSTREAM_INTERNAL_SUBDIRS = frozenset({"libs", "tools"})


def _norm_rel(raw: str) -> str:
    return Path(raw).as_posix().rstrip("/")


def _is_internal_dir(rel: str) -> bool:
    norm = _norm_rel(rel)
    if norm == "port":
        return True
    if (
        norm.startswith("port/")
        and norm != "port/include"
        and not norm.startswith("port/include/")
    ):
        return True
    return any(norm == p or norm.startswith(p + "/") for p in INTERNAL_PREFIXES)


def _iter_build_tables(manifest: dict) -> list[tuple[str, dict]]:
    tables: list[tuple[str, dict]] = []
    if isinstance(manifest.get("build"), dict):
        tables.append(("[build]", manifest["build"]))
    for cond, body in (manifest.get("target") or {}).items():
        if isinstance(body, dict) and isinstance(body.get("build"), dict):
            tables.append((f"[target.{cond}.build]", body["build"]))
    for feat, body in (manifest.get("features") or {}).items():
        if isinstance(body, dict) and (
            "include_dirs" in body or "private_include_dirs" in body
        ):
            tables.append((f"[features.{feat}]", body))
    return tables


def _is_header_file(path: Path) -> bool:
    if path.suffix.lower() in HEADER_SUFFIXES:
        return True
    # Extensionless files could shadow C++ standard headers (e.g. `<vector>`).
    return path.suffix == "" and path.name.lower() in STANDARD


def _is_shadowed(rel_lower: str) -> bool:
    return rel_lower in STANDARD or rel_lower.startswith(SYSTEM_DIRECTORIES)


def check_manifest_boundaries(
    root: Path = ROOT,
    manifest: dict | None = None,
) -> tuple[list[str], list[str], list[str]]:
    """Return ``(public_dirs, private_dirs, errors)`` from ``mcpp.toml``."""
    root = Path(root)
    if manifest is None:
        manifest = tomllib.loads((root / "mcpp.toml").read_text(encoding="utf-8"))

    errors: list[str] = []
    all_public: list[str] = []
    all_private: list[str] = []

    for section, table in _iter_build_tables(manifest):
        raw_inc = list(table.get("include_dirs", []))
        raw_priv = list(table.get("private_include_dirs", []))
        inc = [_norm_rel(d) for d in raw_inc]
        priv = [_norm_rel(d) for d in raw_priv]
        inc_set = set(inc)
        priv_set = set(priv)

        for d in inc:
            target = (root / d).resolve()
            try:
                target.relative_to(root.resolve())
            except ValueError:
                errors.append(
                    f"{section}: include_dirs entry escapes repository: {d!r}"
                )
                continue
            if not target.is_dir():
                errors.append(f"{section}: include_dirs entry does not exist: {d!r}")

        for d in priv:
            if d not in inc_set:
                errors.append(
                    f"{section}: private_include_dirs entry {d!r} is not listed in include_dirs"
                )
            elif d not in all_private:
                all_private.append(d)

        for d in inc:
            if d in priv_set:
                continue
            if _is_internal_dir(d):
                errors.append(
                    f"{section}: internal directory {d!r} is in include_dirs without "
                    "being listed in private_include_dirs"
                )
                continue
            if d not in all_public:
                all_public.append(d)

    if not all_public:
        errors.append("[build]: no effective public include_dirs declared")

    return all_public, all_private, errors


def check_public_tree(
    root: Path,
    public_dirs: list[str],
) -> list[str]:
    """Check public include directories for std/system shadowing, leaks, and collisions."""
    root = Path(root)
    errors: list[str] = []
    seen_headers: dict[str, tuple[str, str]] = {}

    for rel_dir in public_dirs:
        base = root / rel_dir
        if not base.is_dir():
            continue

        allowed_top = PUBLIC_ALLOWED_TOP_DIRS.get(rel_dir)
        for entry in sorted(base.iterdir()):
            name = entry.name
            low_name = name.lower()
            if entry.is_file():
                if _is_header_file(entry):
                    if _is_shadowed(low_name):
                        errors.append(
                            f"{rel_dir}/{name}: top-level header shadows a standard/system header"
                        )
                    else:
                        errors.append(
                            f"{rel_dir}/{name}: unnamespaced top-level header in public include dir"
                        )
                continue

            if not entry.is_dir():
                continue

            if (low_name + "/") in SYSTEM_DIRECTORIES:
                errors.append(
                    f"{rel_dir}/{name}/: directory shadows a system include prefix"
                )
                continue

            if allowed_top is not None and name not in allowed_top:
                errors.append(
                    f"{rel_dir}/{name}/: unexpected top-level directory in public include dir "
                    f"(allowed: {', '.join(sorted(allowed_top))})"
                )

            if rel_dir == "upstream/boost" and name in UPSTREAM_INTERNAL_SUBDIRS:
                # Vendored source/cmake directories live under upstream/boost by
                # upstream layout; they do not shadow standard/system prefixes.
                continue

            for path in sorted(entry.rglob("*")):
                if not path.is_file() or not _is_header_file(path):
                    continue
                rel_header = path.relative_to(base).as_posix()
                rel_lower = rel_header.lower()
                if _is_shadowed(rel_lower):
                    errors.append(
                        f"{rel_dir}/{rel_header}: shadows standard/system header <{rel_header}>"
                    )
                prev = seen_headers.get(rel_lower)
                if prev is not None and prev[0] != rel_dir:
                    errors.append(
                        f"header {rel_header!r} collides across public include dirs "
                        f"{prev[0]!r} and {rel_dir!r}"
                    )
                else:
                    seen_headers[rel_lower] = (rel_dir, rel_header)

    return errors


def _extract_include_flags(entry: dict) -> tuple[list[str], list[str]]:
    """Return ``(i_dirs, isystem_dirs)`` from a compile_commands.json entry."""
    raw_args = entry.get("arguments")
    if not raw_args:
        raw_args = shlex.split(entry.get("command", ""))
    i_dirs: list[str] = []
    isystem_dirs: list[str] = []
    it = iter(raw_args)
    for arg in it:
        if arg == "-I":
            nxt = next(it, "")
            if nxt:
                i_dirs.append(nxt)
        elif arg.startswith("-I") and len(arg) > 2:
            i_dirs.append(arg[2:])
        elif arg == "-isystem":
            nxt = next(it, "")
            if nxt:
                isystem_dirs.append(nxt)
        elif arg.startswith("-isystem") and len(arg) > len("-isystem"):
            isystem_dirs.append(arg[len("-isystem") :])
    return i_dirs, isystem_dirs


def _resolve_flag_dir(raw: str, directory: str) -> Path:
    p = Path(raw)
    if not p.is_absolute() and directory:
        p = Path(directory) / p
    return p.resolve()


def _is_under(path: Path, ancestor: Path) -> bool:
    try:
        path.relative_to(ancestor)
        return True
    except ValueError:
        return False


def _is_package_tu(entry: dict, src_file: Path, root: Path) -> bool:
    """Return True if *entry* compiles a TU belonging to mcpplibs.mwrap.boost."""
    output = entry.get("output", "").replace("\\", "/")
    if "/obj/mcpplibs_mwrap_boost/" in output:
        return True
    src_posix = src_file.as_posix()
    if src_file.name == "boost_closure.cppm" and (
        "/out/boost@" in src_posix or "/mcpplibs_mwrap_boost/" in src_posix
    ):
        return True
    for own_dir in ("src", "port", "upstream", "generated"):
        if _is_under(src_file, root / own_dir):
            return True
    return False


def check_compile_commands(
    target: Path,
    *,
    root: Path = ROOT,
    private_dirs: list[str] | None = None,
) -> list[str]:
    """Verify compile_commands.json entries do not leak private_include_dirs."""
    root = Path(root).resolve()
    target = Path(target)
    if private_dirs is None:
        _, private_dirs, boundary_errors = check_manifest_boundaries(root)
        if boundary_errors:
            return boundary_errors

    resolved_private = [(root / d).resolve() for d in private_dirs]

    if target.is_file():
        databases = [target]
    else:
        databases = sorted(target.glob("target/*/*/compile_commands.json"))
        direct = target / "compile_commands.json"
        if direct.is_file() and direct not in databases:
            databases.append(direct)

    if not databases:
        return [f"no compile_commands.json found under {target}"]

    errors: list[str] = []
    seen_leaks: set[tuple[str, str]] = set()
    checked_isystem: set[Path] = set()

    for db in databases:
        entries = json.loads(db.read_text(encoding="utf-8"))
        for entry in entries:
            directory = entry.get("directory", "")
            src_file = _resolve_flag_dir(entry.get("file", ""), directory)
            is_consumer = not _is_package_tu(entry, src_file, root)
            i_dirs, isystem_dirs = _extract_include_flags(entry)

            for raw in isystem_dirs:
                resolved = _resolve_flag_dir(raw, directory)
                if any(_is_under(resolved, priv) for priv in resolved_private):
                    key = (str(db), str(resolved))
                    if key not in seen_leaks:
                        seen_leaks.add(key)
                        errors.append(
                            f"{db}: private_include_dir {resolved} leaked via -isystem "
                            f"(e.g. for {src_file.name})"
                        )
                checked_isystem.add(resolved)

            if is_consumer:
                for raw in i_dirs:
                    resolved = _resolve_flag_dir(raw, directory)
                    if any(_is_under(resolved, priv) for priv in resolved_private):
                        key = (str(db), str(resolved))
                        if key not in seen_leaks:
                            seen_leaks.add(key)
                            errors.append(
                                f"{db}: private_include_dir {resolved} leaked to consumer "
                                f"{src_file.name} via -I"
                            )

    # Check any repository-local -isystem dirs for top-level std/system shadowing.
    for inc_dir in sorted(checked_isystem):
        if not inc_dir.is_dir() or not _is_under(inc_dir, root):
            continue
        for entry in sorted(inc_dir.iterdir()):
            low = entry.name.lower()
            if entry.is_file() and _is_header_file(entry) and _is_shadowed(low):
                errors.append(
                    f"-isystem {inc_dir}: top-level header {entry.name!r} shadows standard/system header"
                )
            elif entry.is_dir() and (low + "/") in SYSTEM_DIRECTORIES:
                errors.append(
                    f"-isystem {inc_dir}: directory {entry.name!r} shadows system include prefix"
                )

    return errors


def check_headers(
    root: Path = ROOT,
    *,
    compile_commands: list[Path] | None = None,
) -> list[str]:
    """Run all header hygiene checks and return a list of error messages."""
    public_dirs, private_dirs, errors = check_manifest_boundaries(root)
    errors.extend(check_public_tree(root, public_dirs))
    for cc_target in compile_commands or []:
        errors.extend(
            check_compile_commands(cc_target, root=root, private_dirs=private_dirs)
        )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument(
        "--compile-commands",
        action="append",
        type=Path,
        default=[],
        metavar="PATH",
        help="project dir or compile_commands.json file to inspect (repeatable)",
    )
    args = parser.parse_args(argv)
    errors = check_headers(args.root, compile_commands=args.compile_commands)
    for err in errors:
        print(f"error: {err}", file=sys.stderr)
    if errors:
        return 1
    public_dirs, private_dirs, _ = check_manifest_boundaries(args.root)
    extra = (
        f", checked {len(args.compile_commands)} compile database target(s)"
        if args.compile_commands
        else ""
    )
    print(
        f"headers OK (public: {', '.join(public_dirs)}; "
        f"private: {', '.join(private_dirs) or 'none'}{extra})"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
