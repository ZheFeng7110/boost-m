#!/usr/bin/env python3
"""Check compiled Boost library TUs and port/*_extras.cpp for duplicate strong symbols.

Inspired by mcpplibs/mwrap's ``tools/check_symbols.py``. Scans compiled ELF
object files (``*.o``) produced by ``mcpp build`` on Linux using ``nm`` and
fails if any two distinct translation units define the same strong global
symbol (text, data, BSS, read-only/small data, or common: ``T D B R G S C``).

Weak (``W``, ``V``) and unique (``u``) definitions are merged by the linker and
ignored. Host ``build.mcpp`` objects under ``target/.build-mcpp/`` are excluded.

Usage:
    python3 tools/ci/check_symbols.py target
    python3 tools/ci/check_symbols.py target/x86_64-linux-gnu/<fingerprint>
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# Strong global definition symbol types reported by `nm --defined-only -g`:
# text, data, BSS, read-only data, small initialized/uninitialized data, common.
# Weak (W, V) and GNU unique (u) definitions are deduplicated by the linker.
STRONG = frozenset("TDBRGSC")

PACKAGE_OBJ_DIR = "mcpplibs_mwrap_boost"


def tu_key_of(path: Path, base: Path | None = None) -> str | None:
    """Canonical logical TU key for an object file, or None to skip it.

    Under an ``mcpp`` target tree
    (``.../obj/mcpplibs_mwrap_boost/<hash>/<rel>.o``), returns ``<rel>.o`` so
    that the same TU compiled across multiple build fingerprints does not clash
    with itself while distinct TUs (e.g. ``port/thread_extras.o`` vs
    ``upstream/boost/libs/thread/src/pthread/thread.o``) keep distinct keys.

    Host build-script objects under ``.build-mcpp`` and non-package objects
    (when ``obj/`` is present) are ignored. When scanning a plain directory of
    ``.o`` files with no ``obj/`` layout (e.g. in unit tests), falls back to
    the path relative to *base*.
    """
    parts = path.parts
    if ".build-mcpp" in parts:
        return None
    if "obj" in parts:
        idx = parts.index("obj")
        # Expect obj/<package>/<hash>/<rel...>
        if idx + 3 < len(parts) and parts[idx + 1] == PACKAGE_OBJ_DIR:
            return Path(*parts[idx + 3 :]).as_posix()
        return None
    if base is not None:
        try:
            return path.relative_to(base).as_posix()
        except ValueError:
            pass
    return path.name


def is_compiled_tu_key(tu_key: str) -> bool:
    """True for compiled library TUs (upstream/boost/libs/...) and port/*_extras."""
    return tu_key.startswith(("upstream/boost/libs/", "port/"))


def parse_nm_output(nm_output: str) -> dict[Path, set[str]]:
    """Parse ``nm -A --defined-only -g`` output into ``{object_path: {symbols}}``.

    Also accepts single-file ``nm --defined-only -g`` lines without ``file:``
    prefix (keyed under ``Path("")``).
    """
    found: dict[Path, set[str]] = {}
    for line in nm_output.splitlines():
        if not line.strip():
            continue
        if ":" in line:
            file_part, rest = line.split(":", 1)
            fields = rest.split()
            if len(fields) == 3 and fields[1] in STRONG:
                found.setdefault(Path(file_part), set()).add(fields[2])
        else:
            fields = line.split()
            if len(fields) == 3 and fields[1] in STRONG:
                found.setdefault(Path(""), set()).add(fields[2])
    return found


def strong_symbols(nm_output: str) -> set[str]:
    """Return the set of strong global symbols in single-file ``nm`` output."""
    found: set[str] = set()
    for symbols in parse_nm_output(nm_output).values():
        found |= symbols
    return found


def clashes(definitions: dict[str, set[str]]) -> dict[tuple[str, ...], list[str]]:
    """Return symbols defined by more than one TU, grouped by defining TUs."""
    owners: dict[str, set[str]] = {}
    for tu, symbols in definitions.items():
        for symbol in symbols:
            owners.setdefault(symbol, set()).add(tu)
    shared: dict[tuple[str, ...], list[str]] = {}
    for symbol, tus in sorted(owners.items()):
        if len(tus) > 1:
            shared.setdefault(tuple(sorted(tus)), []).append(symbol)
    return shared


def discover_objects(
    directories: list[Path],
    *,
    include_modules: bool = True,
) -> dict[str, list[Path]]:
    """Map canonical TU key -> object file path(s) under *directories*."""
    objects: dict[str, list[Path]] = {}
    for directory in directories:
        resolved = directory.resolve()
        if not resolved.is_dir():
            continue
        for path in sorted(resolved.rglob("*.o")):
            key = tu_key_of(path, base=resolved)
            if key is None:
                continue
            if not include_modules and not is_compiled_tu_key(key):
                continue
            objects.setdefault(key, []).append(path)
    return objects


def _resolve_nm(nm_bin: str | None) -> str:
    if nm_bin:
        return nm_bin
    for candidate in ("nm", "llvm-nm"):
        found = shutil.which(candidate)
        if found:
            return found
    return "nm"


def definitions_under(
    directories: list[Path],
    *,
    include_modules: bool = True,
    nm_bin: str | None = None,
) -> dict[str, set[str]]:
    """Collect strong global symbol definitions per canonical TU key."""
    objects = discover_objects(directories, include_modules=include_modules)
    if not objects:
        return {}

    nm = _resolve_nm(nm_bin)
    path_to_key: dict[Path, str] = {}
    all_paths: list[str] = []
    for key, paths in sorted(objects.items()):
        # Multiple paths for the same TU key only happen when scanning multiple
        # build fingerprints; inspect each and merge into the same TU key.
        for p in paths:
            path_to_key[p] = key
            all_paths.append(str(p))

    definitions: dict[str, set[str]] = {key: set() for key in objects}
    for start in range(0, len(all_paths), 200):
        batch = all_paths[start : start + 200]
        result = subprocess.run(
            [nm, "-A", "--defined-only", "-g", *batch],
            capture_output=True,
            text=True,
            check=True,
        )
        for obj_path, syms in parse_nm_output(result.stdout).items():
            key = path_to_key.get(obj_path) or path_to_key.get(obj_path.resolve())
            if key is not None:
                definitions[key] |= syms
    return definitions


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "directories",
        nargs="+",
        type=Path,
        help="build directory/directories to scan (e.g. target)",
    )
    parser.add_argument(
        "--compiled-only",
        action="store_true",
        help="scan only upstream/boost/libs/** and port/*_extras objects (skip src/*.m.o)",
    )
    parser.add_argument("--nm", default=None, help="path to nm / llvm-nm binary")
    args = parser.parse_args(argv)

    definitions = definitions_under(
        args.directories,
        include_modules=not args.compiled_only,
        nm_bin=args.nm,
    )
    if not definitions:
        dirs = " ".join(str(d) for d in args.directories)
        print(
            f"check_symbols: no object files of {PACKAGE_OBJ_DIR} found under {dirs}",
            file=sys.stderr,
        )
        return 2

    shared = clashes(definitions)
    for tus, symbols in shared.items():
        preview = " ".join(symbols[:20])
        suffix = f" ... (+{len(symbols) - 20} more)" if len(symbols) > 20 else ""
        print(
            f"duplicate strong symbol(s) across {' and '.join(tus)}: {preview}{suffix}",
            file=sys.stderr,
        )
    if shared:
        return 1

    compiled_count = sum(1 for k in definitions if is_compiled_tu_key(k))
    module_count = len(definitions) - compiled_count
    total_symbols = len({s for syms in definitions.values() for s in syms})
    print(
        f"symbols OK ({compiled_count} compiled/port TUs, {module_count} other objects, "
        f"{total_symbols} strong global symbols, 0 clashes)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
