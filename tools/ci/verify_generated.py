#!/usr/bin/env python3
"""Verify that the committed generated files are exactly the generators' output.

The repository commits the outputs of the generation scripts.  Each generator
has a ``--check`` mode that regenerates into a scratch location and compares
byte for byte without touching the tree (``gen_exports.py --check``,
``gen_features.py --check``); this driver runs them from a clean checkout and
finally asserts that no step modified tracked files or left untracked ones.
``ci/check_reachable.py`` then compares the names each module's importers reach
with the CI base, because byte-identical output can still be output that lost
names.

``import_boost.py`` is different from the other steps.  Re-vendoring restores
the upstream files under ``upstream/boost/`` and intentionally removes the
project's vendored patches; ``apply_patches.py`` must be run afterwards.
The workflow runs this optional pair on every run, on the Linux leg only: the
result must be the committed tree, so an edit under ``upstream/boost/`` that no
patch carries, or a patch dropped without its effect, fails.  The AST steps need
only ``clang++`` (no libclang) and the pinned MinGW sysroot.

Usage:
    python3 tools/ci/verify_generated.py
    python3 tools/ci/verify_generated.py --import-boost
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tools"


def git(*args, capture_output=False):
    """Run git in the repository root."""
    return subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=False,
        capture_output=capture_output,
        text=False,
    )


def git_text(*args):
    result = git(*args, capture_output=True)
    if result.returncode != 0:
        return None
    return result.stdout.decode("utf-8", errors="replace")


def assert_clean(step):
    """Fail if *step* changed tracked or non-ignored files."""
    diff = git("diff", "--exit-code", "HEAD", "--")
    status = git_text("status", "--porcelain=v1", "--untracked-files=all")
    if diff.returncode == 0 and not status:
        print("  clean: git diff --exit-code HEAD --")
        return

    print("\n{} left the working tree dirty.".format(step), file=sys.stderr)
    stat = git_text("diff", "--stat", "HEAD", "--")
    if stat:
        print(stat, file=sys.stderr, end="")
    if status:
        print("git status --porcelain:", file=sys.stderr)
        print(status, file=sys.stderr, end="")
    raise SystemExit(1)


def run_step(name, *arguments, check_diff=True):
    command = [sys.executable, str(TOOLS / name), *arguments]
    print("\n==> {}".format(" ".join(command)), flush=True)
    result = subprocess.run(command, cwd=ROOT, check=False)
    if result.returncode != 0:
        raise SystemExit(
            "{} failed with exit code {}".format(name, result.returncode)
        )
    if check_diff:
        assert_clean(name)


def _revision_exists(revision):
    return git("rev-parse", "--verify", revision).returncode == 0


def _base_revisions():
    """The CI base of this run that exists in the clone: the pull request's
    target branch or the push's previous head."""
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    revisions = []

    if event == "pull_request":
        base_ref = os.environ.get("GITHUB_BASE_REF")
        if base_ref:
            revisions.extend(["origin/{}".format(base_ref), base_ref])
    elif event == "push":
        before = os.environ.get("GITHUB_EVENT_BEFORE")
        if before and set(before) != {"0"}:
            revisions.append(before)

    return [r for r in revisions
            if _revision_exists("{}^{{commit}}".format(r))]


def _merge_base():
    """Commit the current changes started from: the merge base with the CI
    base, locally with origin/main; None when neither is known."""
    for base in _base_revisions() or ["origin/main"]:
        rev = git_text("merge-base", base, "HEAD")
        if rev and rev.strip():
            return rev.strip()
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--import-boost",
        action="store_true",
        help="re-import the pinned Boost release and replay the patches first",
    )
    args = parser.parse_args()

    assert_clean("initial checkout")

    if args.import_boost:
        # import_boost intentionally removes the vendored patches, so its
        # intermediate diff is expected.  The following apply_patches step is the
        # idempotent boundary checked by CI and restores the committed state.
        run_step("import_boost.py", check_diff=False)
        run_step("apply_patches.py")

    # Keep this order aligned with docs/architecture.md: provision the pinned
    # target headers, confirm the vendored adaptations are in place, then
    # prove every generated file is current.
    run_step("fetch_mingw_sysroot.py")
    run_step("apply_patches.py")
    run_step("gen_exports.py", "--check")
    # --check proves the lists current; this proves none of them silently
    # lost a name importers could spell.
    base = _merge_base()
    run_step("ci/check_reachable.py", *(["--base", base] if base else []))
    run_step("gen_features.py", "--check")
    run_step("gen_audit.py")
    run_step("gen_audit.py", "--macros")

    assert_clean("all generation steps")
    print("\nAll generated outputs are up to date and idempotent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
