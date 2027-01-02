#!/usr/bin/env python3
"""Change-impact CI selection for Build and Tests & Verify Generation Scripts.

Classifies changed repository paths (from ``git diff --name-only <base> HEAD``
or explicit arguments) into minimal safe execution plans for:

- ``.github/workflows/tests.yml`` (7-platform Group A/B build & test matrix,
  workspace sub-projects ``tests/dll`` and ``tests/test/utf``, coverage
  verification, and ``examples`` + template smoke tests)
- ``.github/workflows/verify-scripts.yml`` (3-platform Clang AST & generator
  verification)

Design invariant: **fail closed**. Any missing/unusable git base revision,
``schedule`` trigger, ``workflow_dispatch`` with ``all``, or unrecognized file
path falls back to a full run.

Usage:
    python3 tools/ci/select_ci.py --event pull_request --base HEAD^1
    python3 tools/ci/select_ci.py --event push --base "$BEFORE"
    python3 tools/ci/select_ci.py --event schedule
    python3 tools/ci/select_ci.py --event workflow_dispatch --scope all
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS_CI = Path(__file__).resolve().parent
if str(TOOLS_CI) not in sys.path:
    sys.path.insert(0, str(TOOLS_CI))

import check_repo

ALL_GROUPS = ["A", "B"]
ALL_SUBPROJECTS = ["boost-m-tests-dll", "boost-m-tests-test-utf"]

# Paths that never affect C++ compilation, tests, examples, or code generation.
# Repository preflight (`tools/ci/check_repo.py`) and tool unit tests still run
# in the `select` job for every PR/push.
NON_BUILD_PREFIXES = (
    "docs/",
    ".agents/",
    "tools/doc-tools/",
    ".github/ISSUE_TEMPLATE/",
)
NON_BUILD_EXACT = frozenset(
    {
        ".github/CODEOWNERS",
        ".github/pull_request_template.md",
        ".github/workflows/check-docs.yml",
        ".github/workflows/check-python.yml",
        ".github/workflows/check-toml.yml",
        ".github/workflows/check-script-cache-drift.yml",
        ".github/workflows/release.yml",
        ".github/workflows/rerun-if-internal.yml",
        "tombi.toml",
        "tests/context/coverage.toml",
        "tests/coroutine2/coverage.toml",
    }
)

# Tooling files that affect neither C++ builds nor AST generation (covered by
# unit tests and/or check_repo.py in `select`).
PREFLIGHT_ONLY_EXACT = frozenset(
    {
        "tools/check_mwrap_release.py",
        "tools/ci/check_cache_drift.py",
        "tools/ci/check_repo.py",
        "tools/ci/update_mcpp_index.py",
    }
)
PREFLIGHT_ONLY_PREFIXES = (
    "tools/port_tests/",
    "tools/tests/",
)

# Paths that affect only the `examples` job (examples, templates, mutex groups).
EXAMPLES_ONLY_PREFIXES = (
    "examples/",
    "templates/",
)
EXAMPLES_ONLY_EXACT = frozenset(
    {
        "tools/ci/test_mutex_groups.py",
        "tools/ci/test_template.py",
    }
)

# Paths that affect `tests.yml` execution (full tests + examples) but not the
# Clang AST generation pipeline (`verify-scripts.yml`).
TESTS_CI_ONLY_EXACT = frozenset(
    {
        ".github/workflows/tests.yml",
        "build.mcpp",
        "mcpp.lock",
        "tools/ci/check_headers.py",
        "tools/ci/check_symbols.py",
        "tools/ci/shard_tests.py",
        "tools/ci/test_coverage.py",
        "tools/ci/test_report.py",
    }
)

# Paths that affect ONLY `verify-scripts.yml` (generator/AST pipeline & setup),
# not C++ builds (unless generated outputs themselves also changed).
VERIFY_ONLY_PREFIXES = (".github/actions/setup-generator/",)
VERIFY_ONLY_EXACT = frozenset(
    {
        ".github/workflows/verify-scripts.yml",
        "tools/apply_patches.py",
        "tools/ast_json.py",
        "tools/boost_common.py",
        "tools/ci/check_reachable.py",
        "tools/ci/verify_generated.py",
        "tools/export_policy.toml",
        "tools/fetch_mingw_sysroot.py",
        "tools/gen_audit.py",
        "tools/gen_exports.py",
        "tools/gen_features.py",
        "tools/import_boost.py",
        "tools/pyproject.toml",
        "tools/uv.lock",
    }
)

# Paths that affect BOTH `tests.yml` (full) AND `verify-scripts.yml`.
FULL_BOTH_PREFIXES = (
    "src/",
    "port/",
    "upstream/",
    "patches/",
    "generated/",
    "mcpp/",
)
FULL_BOTH_EXACT = frozenset(
    {
        "mcpp.toml",
        "xlings.toml",
        "tools/ci/select_ci.py",
        "LICENSE",
        "NOTICE",
    }
)


def _is_top_level_readme(path: str) -> bool:
    return "/" not in path and path.startswith("README") and path.endswith(".md")


def _is_non_build(path: str) -> bool:
    return (
        _is_top_level_readme(path)
        or path in NON_BUILD_EXACT
        or path.startswith(NON_BUILD_PREFIXES)
    )


def _is_preflight_only(path: str) -> bool:
    return path in PREFLIGHT_ONLY_EXACT or path.startswith(PREFLIGHT_ONLY_PREFIXES)


def load_feature_groups(root: Path = ROOT) -> tuple[set[str], set[str]]:
    """Read BOOST_GROUP_A and BOOST_GROUP_B feature sets from tests.yml."""
    wf_path = Path(root) / check_repo.TESTS_WORKFLOW
    env = check_repo.parse_workflow_env(wf_path)
    group_a = {f.strip() for f in env.get("BOOST_GROUP_A", "").split(",") if f.strip()}
    group_b = {f.strip() for f in env.get("BOOST_GROUP_B", "").split(",") if f.strip()}
    return group_a, group_b


def _feature_group_for_test(
    stem_or_dir: str,
    group_a: set[str],
    group_b: set[str],
) -> str:
    """Return ``'A'`` or ``'B'`` for a library test directory or file stem."""
    kebab = stem_or_dir.replace("_", "-")
    if kebab in group_a:
        return "A"
    if kebab in group_b:
        return "B"
    # Match longest prefix for stems like `program_options_invalid_value` or
    # `hof_include` / `units_include`.
    best_group: str | None = None
    best_len = 0
    for feat, grp in [(f, "A") for f in group_a] + [(f, "B") for f in group_b]:
        if kebab.startswith(feat + "-") and len(feat) > best_len:
            best_len = len(feat)
            best_group = grp
    if best_group is not None:
        return best_group
    # Include-only libraries (e.g. scope_exit, spirit, preprocessor, exception)
    # have no feature of their own and run as root tests under Group B.
    return "B"


def _full_selection(*, run_verify_scripts: bool = True, reason: str) -> dict:
    return {
        "mode": "full",
        "run_tests": True,
        "test_groups": list(ALL_GROUPS),
        "run_build": True,
        "subprojects": list(ALL_SUBPROJECTS),
        "root_test_mode": "shard",
        "root_test_filters": [],
        "run_examples": True,
        "run_coverage_verify": True,
        "run_verify_scripts": run_verify_scripts,
        "reason": reason,
    }


def _skip_selection(*, run_verify_scripts: bool = False, reason: str) -> dict:
    return {
        "mode": "skip",
        "run_tests": False,
        "test_groups": [],
        "run_build": False,
        "subprojects": [],
        "root_test_mode": "none",
        "root_test_filters": [],
        "run_examples": False,
        "run_coverage_verify": False,
        "run_verify_scripts": run_verify_scripts,
        "reason": reason,
    }


def select_from_scope(
    scope: str,
    *,
    group_a: set[str],
    group_b: set[str],
) -> dict:
    """Resolve an explicit ``workflow_dispatch`` scope input."""
    tokens = [t.strip() for t in scope.replace(",", " ").split() if t.strip()]
    if not tokens or "all" in tokens:
        return _full_selection(
            run_verify_scripts=True, reason="manual workflow_dispatch (all)"
        )

    run_examples = False
    subprojects: set[str] = set()
    root_filters: set[str] = set()
    groups_hint: set[str] = set()

    for tok in tokens:
        if tok == "examples":
            run_examples = True
        elif tok in ("dll", "boost-m-tests-dll", "tests/dll"):
            subprojects.add("boost-m-tests-dll")
        elif tok in ("utf", "test/utf", "boost-m-tests-test-utf", "tests/test/utf"):
            subprojects.add("boost-m-tests-test-utf")
        else:
            cleaned = tok.removeprefix("tests/").removesuffix(".cpp")
            root_filters.add(cleaned)
            top = cleaned.split("/", 1)[0]
            groups_hint.add(_feature_group_for_test(top, group_a, group_b))

    run_tests = bool(subprojects or root_filters)
    if not run_tests:
        sel = _skip_selection(
            run_verify_scripts=False,
            reason=f"manual workflow_dispatch ({' '.join(tokens)})",
        )
        sel["run_examples"] = run_examples
        sel["mode"] = "targeted" if run_examples else "skip"
        return sel

    if subprojects:
        test_groups = ["A"]
        run_build = True
    elif groups_hint == {"A"}:
        test_groups = ["A"]
        run_build = False
    else:
        test_groups = ["B"]
        run_build = False

    return {
        "mode": "targeted",
        "run_tests": True,
        "test_groups": test_groups,
        "run_build": run_build,
        "subprojects": [s for s in ALL_SUBPROJECTS if s in subprojects],
        "root_test_mode": "filter" if root_filters else "none",
        "root_test_filters": sorted(root_filters),
        "run_examples": run_examples,
        "run_coverage_verify": False,
        "run_verify_scripts": False,
        "reason": f"manual workflow_dispatch ({' '.join(tokens)})",
    }


def existing_root_tests(root: Path = ROOT) -> set[str]:
    """Return discovered root test names matching ``[test].discover`` in ``mcpp.toml``."""
    tests_dir = Path(root) / "tests"
    if not tests_dir.is_dir():
        return set()
    found: set[str] = set()
    for path in tests_dir.rglob("*.cpp"):
        if not path.is_file():
            continue
        rel = path.relative_to(tests_dir).as_posix()
        if rel.startswith(("dll/", "test/utf/")):
            continue
        found.add(rel[:-4])
    return found


def classify_changes(
    changed_paths: Iterable[str] | None,
    *,
    group_a: set[str],
    group_b: set[str],
    root_tests: set[str] | None = None,
) -> dict:
    """Classify *changed_paths* into CI selection flags.

    Passing ``changed_paths=None`` indicates an unavailable diff base and fails
    closed to a full run.
    """
    if changed_paths is None:
        return _full_selection(
            run_verify_scripts=True,
            reason="base revision unavailable; running full matrix",
        )

    paths = sorted({p.strip().replace("\\", "/") for p in changed_paths if p.strip()})
    if not paths:
        return _skip_selection(
            run_verify_scripts=False, reason="no changed files detected"
        )

    full_tests = False
    run_verify_scripts = False
    run_examples = False
    subprojects: set[str] = set()
    root_filter_groups: dict[str, str] = {}
    reasons: list[str] = []

    for path in paths:
        if _is_non_build(path) or _is_preflight_only(path):
            continue

        if path in FULL_BOTH_EXACT or path.startswith(FULL_BOTH_PREFIXES):
            full_tests = True
            run_verify_scripts = True
            reasons.append(f"core/build input changed ({path})")
            continue

        if path in TESTS_CI_ONLY_EXACT:
            full_tests = True
            reasons.append(f"test/build harness changed ({path})")
            continue

        if path in VERIFY_ONLY_EXACT or path.startswith(VERIFY_ONLY_PREFIXES):
            run_verify_scripts = True
            reasons.append(f"generator pipeline changed ({path})")
            continue

        if path in EXAMPLES_ONLY_EXACT or path.startswith(EXAMPLES_ONLY_PREFIXES):
            run_examples = True
            continue

        if path.startswith("tests/"):
            rel = path[len("tests/") :]
            parts = rel.split("/")
            if len(parts) == 1:
                # Top-level file under tests/. Only standalone .cpp test files
                # map to a single test filter; shared headers like
                # tests/test_assert.hpp require the full test suite.
                if rel.endswith(".cpp"):
                    stem = rel[:-4]
                    root_filter_groups[stem] = _feature_group_for_test(
                        stem, group_a, group_b
                    )
                else:
                    full_tests = True
                    reasons.append(f"shared test file changed ({path})")
                continue

            lib_dir = parts[0]
            if lib_dir == "dll":
                subprojects.add("boost-m-tests-dll")
            elif lib_dir == "test":
                if len(parts) >= 2 and parts[1] == "utf":
                    subprojects.add("boost-m-tests-test-utf")
                elif len(parts) >= 2 and parts[1] == "included":
                    root_filter_groups["test/included/"] = "B"
                elif len(parts) == 2 and parts[1].endswith(".cpp"):
                    # Standalone root test under tests/test/ (e.g. tests/test/custom_types.cpp).
                    root_filter_groups[f"test/{parts[1][:-4]}"] = "B"
                else:
                    # Shared metadata/helpers (e.g. tests/test/coverage.toml) cover both
                    # boost-m-tests-test-utf and all root tests under tests/test/
                    # (test/custom_types + test/included/*).
                    subprojects.add("boost-m-tests-test-utf")
                    root_filter_groups["test/"] = "A"
            else:
                root_filter_groups[f"{lib_dir}/"] = _feature_group_for_test(
                    lib_dir, group_a, group_b
                )
            continue

        # Unknown path: fail closed so nothing is silently skipped.
        full_tests = True
        run_verify_scripts = True
        reasons.append(f"unrecognized path ({path})")

    if full_tests:
        return _full_selection(
            run_verify_scripts=run_verify_scripts,
            reason=reasons[0] if reasons else "full test matrix required",
        )

    # Prune dead root-test filters (e.g. deleted tests/*.cpp or non-test files
    # under unsupported libs like tests/context/) because `mcpp test` exits 2
    # when a positional filter matches zero tests.
    if root_tests is not None and root_filter_groups:
        root_filter_groups = {
            flt: grp
            for flt, grp in root_filter_groups.items()
            if any(flt in name for name in root_tests)
        }

    root_filters = set(root_filter_groups)
    root_groups = set(root_filter_groups.values())

    run_tests = bool(subprojects or root_filters)
    if not run_tests and not run_examples:
        if run_verify_scripts:
            return _skip_selection(
                run_verify_scripts=True,
                reason=reasons[0] if reasons else "generator-only changes",
            )
        return _skip_selection(
            run_verify_scripts=False,
            reason="non-build/docs-only changes; skipping compile and AST legs",
        )

    if not run_tests:
        sel = _skip_selection(
            run_verify_scripts=run_verify_scripts,
            reason="examples/templates-only changes",
        )
        sel["mode"] = "targeted"
        sel["run_examples"] = True
        return sel

    # Targeted test run:
    # - Subprojects (tests/dll, tests/test/utf) run on Group A after building
    #   Group A objects for reuse.
    # - Pure root-test changes run on a single group leg with mcpp test
    #   compiling only what the filtered tests need.
    if subprojects:
        test_groups = ["A"]
        run_build = True
    elif root_groups == {"A"}:
        test_groups = ["A"]
        run_build = False
    else:
        test_groups = ["B"]
        run_build = False

    targets_desc: list[str] = []
    if subprojects:
        targets_desc.append(
            "subprojects=" + ",".join(s for s in ALL_SUBPROJECTS if s in subprojects)
        )
    if root_filters:
        targets_desc.append("filters=" + ",".join(sorted(root_filters)))
    if run_examples:
        targets_desc.append("examples")

    return {
        "mode": "targeted",
        "run_tests": True,
        "test_groups": test_groups,
        "run_build": run_build,
        "subprojects": [s for s in ALL_SUBPROJECTS if s in subprojects],
        "root_test_mode": "filter" if root_filters else "none",
        "root_test_filters": sorted(root_filters),
        "run_examples": run_examples,
        "run_coverage_verify": False,
        "run_verify_scripts": run_verify_scripts,
        "reason": "targeted test selection (" + "; ".join(targets_desc) + ")",
    }


def _git_changed_paths(base: str, root: Path = ROOT) -> list[str] | None:
    if not base or set(base) == {"0"}:
        return None
    proc = subprocess.run(
        ["git", "-c", "core.quotePath=false", "diff", "--name-only", base, "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if proc.returncode != 0:
        return None
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def write_github_output(selection: dict, output_path: Path) -> None:
    """Append selection outputs in GitHub Actions ``$GITHUB_OUTPUT`` format."""
    lines = [
        f"mode={selection['mode']}",
        f"run_tests={'true' if selection['run_tests'] else 'false'}",
        f"test_groups={json.dumps(selection['test_groups'])}",
        f"run_build={'true' if selection['run_build'] else 'false'}",
        f"subprojects={json.dumps(selection['subprojects'])}",
        f"root_test_mode={selection['root_test_mode']}",
        f"root_test_filters={json.dumps(selection['root_test_filters'])}",
        f"run_examples={'true' if selection['run_examples'] else 'false'}",
        f"run_coverage_verify={'true' if selection['run_coverage_verify'] else 'false'}",
        f"run_verify_scripts={'true' if selection['run_verify_scripts'] else 'false'}",
        f"reason={selection['reason']}",
    ]
    with output_path.open("a", encoding="utf-8") as stream:
        for line in lines:
            stream.write(line + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument(
        "--event",
        default=os.environ.get("GITHUB_EVENT_NAME", "pull_request"),
        help="GitHub Actions event name (pull_request, push, schedule, workflow_dispatch)",
    )
    parser.add_argument("--base", default="", help="git base revision for diff")
    parser.add_argument(
        "--scope",
        default="all",
        help="workflow_dispatch scope ('all', 'examples', or test filters)",
    )
    parser.add_argument(
        "--changed",
        action="append",
        default=None,
        help="explicit changed file path (repeatable; skips git diff)",
    )
    args = parser.parse_args(argv)

    group_a, group_b = load_feature_groups(args.root)
    root_tests = existing_root_tests(args.root)

    if args.event == "schedule":
        selection = _full_selection(
            run_verify_scripts=True, reason="scheduled full matrix run"
        )
    elif args.event == "workflow_dispatch":
        selection = select_from_scope(args.scope, group_a=group_a, group_b=group_b)
    elif args.changed is not None:
        selection = classify_changes(
            args.changed, group_a=group_a, group_b=group_b, root_tests=root_tests
        )
    else:
        changed = _git_changed_paths(args.base, root=args.root)
        selection = classify_changes(
            changed, group_a=group_a, group_b=group_b, root_tests=root_tests
        )

    print(json.dumps(selection, indent=2))
    gh_output = os.environ.get("GITHUB_OUTPUT")
    if gh_output:
        write_github_output(selection, Path(gh_output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
