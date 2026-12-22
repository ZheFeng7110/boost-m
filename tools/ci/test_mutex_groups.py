#!/usr/bin/env python3
"""Exercise the published mcpp resolver and the backend consumer examples."""

import argparse
import json
import platform
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples" / "mutex-groups"
PACKAGE = "mcpplibs.mwrap.boost"

# Expected member suffix and source for asio.backend and regex.backend.
CASES = {
    "asio-default": (("none", "default"), ("none", "default")),
    "asio-openssl": (("openssl", "request"), ("none", "default")),
    "asio-wolfssl": (("wolfssl", "request"), ("none", "default")),
    "regex-default": ((None, "dormant"), ("none", "default")),
    "regex-icu": ((None, "dormant"), ("icu", "request")),
    "transitive-gate": (("wolfssl", "request"), ("none", "default")),
    "diamond/app-override": (("wolfssl", "decision"), ("icu", "decision")),
    "diamond/app-decisions": (("openssl", "decision"), ("none", "decision")),
}
REFUSALS = {
    "gate-refusal": ("feature-mutex-group-gate", {"asio.backend": "gate"}),
    "diamond/app-conflict": (
        "feature-mutex-group-conflict",
        {"asio.backend": "conflict", "regex.backend": "conflict"},
    ),
}
TLS_PACKAGES = {"compat.openssl", "compat.wolfssl"}
BACKEND_PACKAGES = TLS_PACKAGES | {"compat.icu"}


def why(directory, toolchain, *args, exit_code=0):
    result = subprocess.run(
        [
            "mcpp",
            "why",
            "features",
            "--toolchain",
            toolchain,
            "--format",
            "json",
            *args,
        ],
        cwd=directory,
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != exit_code:
        raise SystemExit(result.stdout + result.stderr)
    return json.loads(result.stdout)


def check_selection(report, expected):
    data = report["data"]
    groups = {
        g["group"]: g
        for g in data["groups"]
        if g["package"] == PACKAGE and g["instance"] == "target"
    }
    for gate, (member, source) in zip(("asio", "regex"), expected):
        group = groups[gate + ".backend"]
        active = f"backend-{gate}-{member}" if member else None
        assert (group["active"], group["source"]) == (active, source), group
        assert group["status"] == ("ok" if member else "dormant"), group
        assert group["gate_active"] == bool(member), group
    packages = {p["package"]["canonical"].split("@")[0]: p for p in data["packages"]}
    tls = expected[0][0]
    selected = {"compat." + tls} if tls in ("openssl", "wolfssl") else set()
    if expected[1][0] == "icu":
        selected.add("compat.icu")
    assert packages.keys() & BACKEND_PACKAGES == selected, packages.keys()
    if tls == "wolfssl":
        assert "asio" in packages["compat.wolfssl"]["features"]["active"]
    active = set(packages[PACKAGE]["features"]["active"])
    for gate, (member, _) in zip(("asio", "regex"), expected):
        members = set(groups[gate + ".backend"]["members"])
        assert active & members == ({f"backend-{gate}-{member}"} if member else set())
    return selected


def run_case(case, toolchain):
    directory = EXAMPLES / case
    print(f"\n==> {case}", flush=True)
    if case in REFUSALS:
        reason, statuses = REFUSALS[case]
        report = why(directory, toolchain, exit_code=2)
        assert any(d["code"] == "prepare." + reason for d in report["diagnostics"]), (
            report
        )
        groups = {g["group"]: g["status"] for g in report["data"]["groups"]}
        assert all(groups.get(group) == status for group, status in statuses.items()), (
            groups
        )
        build = subprocess.run(
            ["mcpp", "build", "--configure-only", "--toolchain", toolchain],
            cwd=directory,
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        assert build.returncode == 2 and f"[{reason}]" in build.stderr, build
        return

    expected = CASES[case]
    selected = check_selection(why(directory, toolchain), expected)
    subprocess.run(["mcpp", "run", "--toolchain", toolchain], cwd=directory, check=True)
    lock_path = directory / "mcpp.lock"
    lock = (
        tomllib.loads(lock_path.read_text(encoding="utf-8"))
        if lock_path.exists()
        else {}
    )
    assert set(lock.get("package", {})) & BACKEND_PACKAGES == selected, lock
    if sys.platform == "linux":
        # ICU is built statically with embedded data for every selected backend.
        launch = json.loads(
            subprocess.check_output(
                ["mcpp", "run", "--toolchain", toolchain, "--print-launch"],
                cwd=directory,
                encoding="utf-8",
            )
        )["data"]
        needed = subprocess.check_output(
            ["readelf", "-d", launch["program"]], text=True
        )
        has_icu = any(
            "(NEEDED)" in line and "[libicu" in line for line in needed.splitlines()
        )
        assert not has_icu, needed
        # Check static backend symbols, including after root arbitration.
        symbols = subprocess.check_output(
            ["nm", "--defined-only", launch["program"]], text=True
        )
        assert any(line.endswith(" icudt78_dat") for line in symbols.splitlines()) == (
            "compat.icu" in selected
        ), selected
        for package, symbol in (
            ("compat.openssl", "OpenSSL_version"),
            ("compat.wolfssl", "wolfSSL_lib_version"),
        ):
            if package not in selected:
                assert all(
                    not line.endswith(" " + symbol) for line in symbols.splitlines()
                ), symbol


def check_log_group(toolchain):
    for features, active, source, status, code in (
        ("optional", None, "dormant", "dormant", 0),
        ("log", None, "none", "ok", 0),
        ("log,backend-log-avx2", "backend-log-avx2", "request", "ok", 0),
        ("log,backend-log-ssse3", "backend-log-ssse3", "request", "ok", 0),
        ("backend-log-avx2", None, None, "gate", 2),
        ("log,backend-log-avx2,backend-log-ssse3", None, None, "conflict", 2),
    ):
        if active is not None and platform.machine().lower() not in ("x86_64", "amd64"):
            # The resolver accepts these features, but build.mcpp rejects
            # the SIMD profiles on non-x86_64 targets. Verify that refusal.
            report = why(ROOT, toolchain, "--features", features, exit_code=2)
            assert any(
                d["code"] == "prepare.failed"
                and "only valid on arch 'x86_64'" in d["message"]
                for d in report["diagnostics"]
            ), report
            continue
        report = why(ROOT, toolchain, "--features", features, exit_code=code)
        group = next(
            g
            for g in report["data"]["groups"]
            if g["package"] == PACKAGE and g["group"] == "log.dump"
        )
        assert group["status"] == status, group
        if code == 0:
            assert (group["active"], group["source"]) == (active, source), group
        else:
            reason = "prepare.feature-mutex-group-" + status
            assert any(d["code"] == reason for d in report["diagnostics"]), report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--toolchain", required=True)
    parser.add_argument("--case", action="append", choices=[*CASES, *REFUSALS])
    args = parser.parse_args()
    check_selection(
        why(ROOT, args.toolchain, "--features", "optional"),
        ((None, "dormant"), (None, "dormant")),
    )
    check_selection(
        why(ROOT, args.toolchain, "--features", "beast"),
        (("none", "default"), ("none", "default")),
    )
    check_selection(
        why(ROOT, args.toolchain, "--features", "asio,backend-asio-none"),
        (("none", "request"), ("none", "default")),
    )
    check_log_group(args.toolchain)
    for case in args.case or [*CASES, *REFUSALS]:
        run_case(case, args.toolchain)
    print("mutex groups OK", flush=True)


if __name__ == "__main__":
    main()
