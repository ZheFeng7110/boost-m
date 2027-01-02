#!/usr/bin/env python3
"""Unified fast repository-invariant preflight for local dev and CI.

Replaces duplicated inline checks in ``.github/workflows/tests.yml`` and chains
all sub-second metadata/structure checks into a single entry point:

1. ``mcpp_version``   — ``xlings.toml`` pin matches ``tests.yml`` ``MCPP_VERSION``
                        and satisfies ``[package].mcpp`` in ``mcpp.toml`` and
                        ``mcpp/mcpp.toml.in``.
2. ``feature_groups`` — ``BOOST_GROUP_A`` and ``BOOST_GROUP_B`` in ``tests.yml``
                        are non-empty, duplicate-free, disjoint, and cover every
                        library feature in ``mcpp.toml`` (excluding aggregates
                        and ``backend-*`` profiles).
3. ``manifest_sync``  — ``tools/gen_features.py --check`` (committed ``mcpp.toml``,
                        ``mcpp/generated/*.toml``, and ``generated/meta/*.lst``
                        match ``mcpp/mcpp.toml.in`` and ``mcpp/features/*.toml``).
4. ``release``        — ``tools/check_mwrap_release.py`` (coordinates, version
                        scheme, notices, retained document SHA-256s, READMEs).
5. ``docs``           — ``tools/doc-tools/check_docs.py`` (``.agents/`` layout,
                        front matter, index freshness, links, citation rules).
6. ``coverage``       — ``tools/ci/test_coverage.py check`` (committed
                        ``tests/*/coverage.toml`` inventories & custom types).
7. ``headers``        — ``tools/ci/check_headers.py`` (``include_dirs`` vs
                        ``private_include_dirs`` boundary and public tree hygiene).

Usage:
    python3 tools/ci/check_repo.py
    python3 tools/ci/check_repo.py --only mcpp_version --only feature_groups
    python3 tools/ci/check_repo.py --skip docs
"""

from __future__ import annotations

import argparse
import contextlib
import io
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"
DOC_TOOLS = TOOLS / "doc-tools"

for _p in (TOOLS, TOOLS / "ci", DOC_TOOLS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import check_docs as doc_checker
import check_headers as header_checker
import test_coverage as coverage_checker

import check_mwrap_release as release_checker

TESTS_WORKFLOW = Path(".github/workflows/tests.yml")
AGGREGATE_FEATURES = frozenset({"all-modules"})

_ENV_LINE_RE = re.compile(
    r'^\s{2}([A-Z][A-Z0-9_]*):\s*(?:"([^"]*)"|\'([^\']*)\'|(\S+))\s*$'
)


def parse_workflow_env(workflow_path: Path) -> dict[str, str]:
    """Extract top-level ``env:`` key/value pairs from a GitHub Actions workflow."""
    text = workflow_path.read_text(encoding="utf-8")
    in_env = False
    result: dict[str, str] = {}
    for line in text.splitlines():
        if not in_env:
            if line.rstrip() == "env:":
                in_env = True
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line.startswith(" "):
            break
        m = _ENV_LINE_RE.match(line)
        if m:
            key = m.group(1)
            val = next(g for g in m.groups()[1:] if g is not None)
            result[key] = val
    return result


def _parse_version_tuple(version: str) -> tuple[int, ...] | None:
    parts = version.strip().split(".")
    if not parts or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)


def check_mcpp_version_alignment(
    root: Path = ROOT,
    *,
    expected_mcpp_version: str | None = None,
) -> list[str]:
    """Check xlings.toml mcpp pin against tests.yml MCPP_VERSION and manifests."""
    root = Path(root)
    errors: list[str] = []

    xlings_path = root / "xlings.toml"
    if not xlings_path.is_file():
        return ["xlings.toml is missing"]
    xlings = tomllib.loads(xlings_path.read_text(encoding="utf-8"))
    pinned = xlings.get("dependencies", {}).get("mcpp")
    if not pinned:
        return ["xlings.toml: missing [dependencies].mcpp"]

    if expected_mcpp_version is None:
        workflow_path = root / TESTS_WORKFLOW
        if not workflow_path.is_file():
            errors.append(f"{TESTS_WORKFLOW.as_posix()} is missing")
        else:
            wf_env = parse_workflow_env(workflow_path)
            wf_mcpp = wf_env.get("MCPP_VERSION")
            if not wf_mcpp:
                errors.append(
                    f"{TESTS_WORKFLOW.as_posix()}: missing top-level env.MCPP_VERSION"
                )
            elif wf_mcpp != pinned:
                errors.append(
                    f"mcpp version mismatch: xlings.toml pins {pinned!r}, "
                    f"but {TESTS_WORKFLOW.as_posix()} sets MCPP_VERSION={wf_mcpp!r}"
                )
    elif expected_mcpp_version != pinned:
        errors.append(
            f"mcpp version mismatch: xlings.toml pins {pinned!r}, "
            f"but expected {expected_mcpp_version!r}"
        )

    pinned_tuple = _parse_version_tuple(pinned)
    manifest_floors: dict[str, str] = {}
    for rel in ("mcpp.toml", "mcpp/mcpp.toml.in"):
        path = root / rel
        if not path.is_file():
            continue
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        req = data.get("package", {}).get("mcpp")
        if not req:
            errors.append(f"{rel}: missing [package].mcpp version requirement")
            continue
        manifest_floors[rel] = req
        m = re.fullmatch(r">=\s*([0-9]+(?:\.[0-9]+)*)", req.strip())
        if m and pinned_tuple is not None:
            floor_tuple = _parse_version_tuple(m.group(1))
            if floor_tuple is not None and pinned_tuple < floor_tuple:
                errors.append(
                    f"{rel}: [package].mcpp = {req!r} is newer than xlings.toml pin {pinned!r}"
                )

    if (
        "mcpp.toml" in manifest_floors
        and "mcpp/mcpp.toml.in" in manifest_floors
        and manifest_floors["mcpp.toml"] != manifest_floors["mcpp/mcpp.toml.in"]
    ):
        errors.append(
            "mcpp.toml and mcpp/mcpp.toml.in disagree on [package].mcpp: "
            f"{manifest_floors['mcpp.toml']!r} vs {manifest_floors['mcpp/mcpp.toml.in']!r}"
        )

    return errors


def _parse_group_list(raw: str | Iterable[str]) -> list[str]:
    if isinstance(raw, str):
        return [item.strip() for item in raw.split(",") if item.strip()]
    return [item.strip() for item in raw if item.strip()]


def check_feature_groups(
    root: Path = ROOT,
    *,
    group_a: str | Iterable[str] | None = None,
    group_b: str | Iterable[str] | None = None,
) -> list[str]:
    """Validate that BOOST_GROUP_A and BOOST_GROUP_B partition every library feature."""
    root = Path(root)
    errors: list[str] = []

    manifest_path = root / "mcpp.toml"
    if not manifest_path.is_file():
        return ["mcpp.toml is missing"]
    manifest = tomllib.loads(manifest_path.read_text(encoding="utf-8"))
    features = manifest.get("features", {})

    if group_a is None or group_b is None:
        workflow_path = root / TESTS_WORKFLOW
        if not workflow_path.is_file():
            return [f"{TESTS_WORKFLOW.as_posix()} is missing"]
        wf_env = parse_workflow_env(workflow_path)
        if group_a is None:
            group_a = wf_env.get("BOOST_GROUP_A", "")
        if group_b is None:
            group_b = wf_env.get("BOOST_GROUP_B", "")

    list_a = _parse_group_list(group_a)
    list_b = _parse_group_list(group_b)
    if not list_a:
        errors.append("BOOST_GROUP_A is empty")
    if not list_b:
        errors.append("BOOST_GROUP_B is empty")

    dup_a = sorted({x for x in list_a if list_a.count(x) > 1})
    dup_b = sorted({x for x in list_b if list_b.count(x) > 1})
    if dup_a:
        errors.append(f"BOOST_GROUP_A contains duplicates: {', '.join(dup_a)}")
    if dup_b:
        errors.append(f"BOOST_GROUP_B contains duplicates: {', '.join(dup_b)}")

    set_a, set_b = set(list_a), set(list_b)
    overlap = sorted(set_a & set_b)
    if overlap:
        errors.append(f"group A and B overlap: {', '.join(overlap)}")

    profiles = {name for name in features if name.startswith("backend-")}
    libraries = set(features) - AGGREGATE_FEATURES - profiles

    missing = sorted(libraries - set_a - set_b)
    unknown = sorted((set_a | set_b) - set(features))
    non_library = sorted(((set_a | set_b) & set(features)) - libraries)

    if missing:
        errors.append(f"feature groups miss library feature(s): {', '.join(missing)}")
    if unknown:
        errors.append(
            f"feature groups reference unknown feature(s): {', '.join(unknown)}"
        )
    if non_library:
        errors.append(
            f"feature groups must not include aggregates or backend profiles: {', '.join(non_library)}"
        )

    return errors


def check_manifest_sync(root: Path = ROOT) -> list[str]:
    """Run ``tools/gen_features.py --check`` to verify generated manifest files."""
    script = Path(root) / "tools" / "gen_features.py"
    if not script.is_file():
        return ["tools/gen_features.py is missing"]
    proc = subprocess.run(
        [sys.executable, str(script), "--check"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip() or f"exit {proc.returncode}"
        return [f"gen_features.py --check failed: {msg}"]
    return []


def check_release_meta(root: Path = ROOT, *, tag: str | None = None) -> list[str]:
    """Run release coordinate, notice, retained-document, and README checks."""
    _, errors = release_checker.check_release(root=root, tag=tag)
    return errors


def check_docs_meta(root: Path = ROOT) -> list[str]:
    """Run document layout, front-matter, index, and link checks."""
    return doc_checker.check(root=root)


def check_coverage_meta(root: Path = ROOT) -> list[str]:
    """Run static checks on committed ``tests/*/coverage.toml`` inventories."""
    root = Path(root)
    if root.resolve() == ROOT.resolve():
        buf_out, buf_err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
            rc = coverage_checker.main(["check"])
        if rc != 0:
            detail = buf_err.getvalue().strip() or buf_out.getvalue().strip()
            return [line.strip() for line in detail.splitlines() if line.strip()] or [
                "test_coverage.py check failed"
            ]
        return []
    script = root / "tools" / "ci" / "test_coverage.py"
    if not script.is_file():
        return ["tools/ci/test_coverage.py is missing"]
    proc = subprocess.run(
        [sys.executable, str(script), "check"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return [line.strip() for line in detail.splitlines() if line.strip()] or [
            f"test_coverage.py check failed (exit {proc.returncode})"
        ]
    return []


def check_headers_meta(root: Path = ROOT) -> list[str]:
    """Run manifest include_dirs boundary and public header hygiene checks."""
    return header_checker.check_headers(root=root)


ALL_CHECKS = (
    "mcpp_version",
    "feature_groups",
    "manifest_sync",
    "release",
    "docs",
    "coverage",
    "headers",
)


def run_checks(
    root: Path = ROOT,
    *,
    only: Iterable[str] | None = None,
    skip: Iterable[str] | None = None,
    tag: str | None = None,
    group_a: str | None = None,
    group_b: str | None = None,
    expected_mcpp_version: str | None = None,
) -> dict[str, list[str]]:
    """Run selected repo-invariant checks and return ``{check_name: [errors]}``."""
    selected = list(ALL_CHECKS)
    if only:
        only_set = set(only)
        selected = [c for c in selected if c in only_set]
    if skip:
        skip_set = set(skip)
        selected = [c for c in selected if c not in skip_set]

    dispatch = {
        "mcpp_version": lambda: check_mcpp_version_alignment(
            root, expected_mcpp_version=expected_mcpp_version
        ),
        "feature_groups": lambda: check_feature_groups(
            root, group_a=group_a, group_b=group_b
        ),
        "manifest_sync": lambda: check_manifest_sync(root),
        "release": lambda: check_release_meta(root, tag=tag),
        "docs": lambda: check_docs_meta(root),
        "coverage": lambda: check_coverage_meta(root),
        "headers": lambda: check_headers_meta(root),
    }

    results: dict[str, list[str]] = {}
    for name in selected:
        results[name] = dispatch[name]()
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument(
        "--only",
        action="append",
        choices=ALL_CHECKS,
        help="run only the named check(s) (repeatable)",
    )
    parser.add_argument(
        "--skip",
        action="append",
        choices=ALL_CHECKS,
        help="skip the named check(s) (repeatable)",
    )
    parser.add_argument("--tag", help="release tag passed to release coordinate check")
    parser.add_argument(
        "--expected-mcpp-version",
        default=None,
        help="override expected MCPP_VERSION instead of reading tests.yml",
    )
    parser.add_argument(
        "--from-env",
        action="store_true",
        help="read MCPP_VERSION / BOOST_GROUP_A / BOOST_GROUP_B from process env when set",
    )
    args = parser.parse_args(argv)

    expected_mcpp = args.expected_mcpp_version
    group_a = None
    group_b = None
    if args.from_env:
        expected_mcpp = expected_mcpp or os.environ.get("MCPP_VERSION")
        group_a = os.environ.get("BOOST_GROUP_A")
        group_b = os.environ.get("BOOST_GROUP_B")

    results = run_checks(
        args.root,
        only=args.only,
        skip=args.skip,
        tag=args.tag,
        group_a=group_a,
        group_b=group_b,
        expected_mcpp_version=expected_mcpp,
    )

    failed = 0
    for name, errors in results.items():
        if errors:
            failed += 1
            print(f"[fail] {name} ({len(errors)} issue(s))", file=sys.stderr)
            for err in errors:
                print(f"  - {err}", file=sys.stderr)
        else:
            print(f"[ok]   {name}")

    if failed:
        print(f"\ncheck_repo: {failed}/{len(results)} check(s) failed", file=sys.stderr)
        return 1
    print(f"check_repo OK ({len(results)} checks passed)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
