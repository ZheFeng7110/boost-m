#!/usr/bin/env python3
"""Compile-time sharding helper for root ``mcpp test`` runs.

``mcpp test --shard I/N`` compiles every discovered test program before
sharding execution.  Positional filter patterns, by contrast, filter before
compilation using substring matching (``name.find(filter) != npos``).

This script groups discovered tests into connected components under the
substring relation so that shards are strictly disjoint and complete under
``mcpp``'s matcher, balances the components across ``N`` shards via weighted
LPT (biasing shard 1 for Group A's extra ``build`` + sub-project work), and
reduces each shard to a minimal set of covering filter strings.
"""

import argparse
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def substring_components(names: list[str]) -> list[list[str]]:
    """Group test names into connected components under ``a in b``."""
    unique = sorted(set(names))
    if not unique:
        return []
    parent = {name: name for name in unique}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb

    for a in unique:
        for b in unique:
            if a != b and a in b:
                union(a, b)

    groups: dict[str, list[str]] = defaultdict(list)
    for name in unique:
        groups[find(name)].append(name)

    return sorted(sorted(comp) for comp in groups.values())


def test_weight(name: str) -> float:
    """Return heuristic compile weight for a root test name."""
    return 0.5 if name.startswith("test/included/") else 1.0


def partition_shards(
    names: list[str],
    total_shards: int,
    shard1_bias: float = 30.0,
) -> list[list[str]]:
    """Deterministically assign substring components across *total_shards*."""
    if total_shards < 1:
        raise ValueError(f"total_shards must be >= 1, got {total_shards}")
    components = substring_components(names)
    components.sort(
        key=lambda comp: (-sum(test_weight(n) for n in comp), -len(comp), comp[0])
    )

    weights = [shard1_bias if total_shards > 1 else 0.0] + [0.0] * (total_shards - 1)
    bins: list[list[str]] = [[] for _ in range(total_shards)]

    for comp in components:
        target = min(range(total_shards), key=lambda idx: (weights[idx], idx))
        bins[target].extend(comp)
        weights[target] += sum(test_weight(n) for n in comp)

    for bucket in bins:
        bucket.sort()
    return bins


def minimal_filters(shard_names: list[str]) -> list[str]:
    """Return minimal substring filters covering *shard_names*."""
    ordered = sorted(set(shard_names), key=lambda x: (len(x), x))
    kept: list[str] = []
    for name in ordered:
        if not any(existing in name for existing in kept):
            kept.append(name)
    return kept


def selected_by(filters: list[str], name: str) -> bool:
    """Match ``mcpp``'s positional test filter semantics (substring match)."""
    return not filters or any(f in name for f in filters)


def verify_partition(
    all_names: list[str],
    shard_filters: list[list[str]],
) -> list[list[str]]:
    """Assert that *shard_filters* partition *all_names* disjointly and completely."""
    expected = set(all_names)
    matched_shards: list[list[str]] = []
    seen: dict[str, int] = {}

    for idx, filters in enumerate(shard_filters):
        if len(expected) >= len(shard_filters) and not filters:
            raise ValueError(f"shard {idx + 1}/{len(shard_filters)} has empty filters")
        matched = sorted(name for name in expected if selected_by(filters, name))
        for name in matched:
            if name in seen:
                raise ValueError(
                    f"test {name!r} matched by both shard {seen[name] + 1} "
                    f"and shard {idx + 1}"
                )
            seen[name] = idx
        matched_shards.append(matched)

    missing = sorted(expected - set(seen))
    if missing:
        raise ValueError(f"tests missing from partition: {missing[:5]}")
    return matched_shards


def parse_shard_spec(spec: str) -> tuple[int, int]:
    """Parse ``I/N`` into ``(index, total)`` with ``1 <= index <= total``."""
    parts = spec.split("/")
    if len(parts) != 2:
        raise ValueError(f"invalid shard spec {spec!r} (expected I/N)")
    try:
        index, total = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise ValueError(f"invalid shard spec {spec!r} (expected I/N)") from exc
    if not (1 <= index <= total):
        raise ValueError(
            f"invalid shard spec {spec!r} (expected 1 <= I <= N, got {index}/{total})"
        )
    return index, total


def discover_tests(mcpp_bin: str = "mcpp", cwd: Path = ROOT) -> list[str]:
    """Return root test names reported by ``mcpp test --list``."""
    out = subprocess.check_output([mcpp_bin, "test", "--list"], cwd=cwd, text=True)
    return [line.strip() for line in out.splitlines() if line.strip()]


def build_test_command(
    mcpp_bin: str,
    filters: list[str],
    *,
    toolchain: str | None = None,
    features: str | None = None,
    message_format: str | None = None,
    strict: bool = False,
    passthrough: list[str] | None = None,
) -> list[str]:
    """Build the ``mcpp test`` command line for a shard or filter set."""
    cmd = [mcpp_bin, "test"]
    if strict:
        cmd.append("--strict")
    if toolchain:
        cmd.extend(["--toolchain", toolchain])
    if features:
        cmd.extend(["--features", features])
    if message_format:
        cmd.extend(["--message-format", message_format])
    cmd.extend(filters)
    if passthrough:
        cmd.append("--")
        cmd.extend(passthrough)
    return cmd


def cmd_check(args: argparse.Namespace) -> int:
    all_names = discover_tests(args.mcpp)
    shards = partition_shards(all_names, args.shards)
    shard_filters = [minimal_filters(shard) for shard in shards]
    verified = verify_partition(all_names, shard_filters)

    for idx, (expected, filters) in enumerate(zip(verified, shard_filters), start=1):
        out = subprocess.check_output(
            [args.mcpp, "test", "--list", *filters], cwd=ROOT, text=True
        )
        got = [line.strip() for line in out.splitlines() if line.strip()]
        if set(got) != set(expected):
            print(
                f"shard {idx}/{args.shards}: mcpp --list mismatch "
                f"(expected {len(expected)}, got {len(got)})",
                file=sys.stderr,
            )
            return 1
        cmdline_chars = sum(len(f) + 1 for f in filters)
        print(
            f"shard {idx}/{args.shards}: {len(expected)}/{len(all_names)} tests "
            f"({len(filters)} filters, {cmdline_chars} chars)"
        )
    print(f"shard partition OK ({len(all_names)} tests across {args.shards} shards)")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    if args.filters_json:
        raw_filters = json.loads(args.filters_json)
        if not isinstance(raw_filters, list) or not all(
            isinstance(f, str) and f.strip() for f in raw_filters
        ):
            raise ValueError(
                f"--filters-json must be a JSON array of non-empty strings, got {raw_filters!r}"
            )
        filters = [f.strip() for f in raw_filters]
        print(
            f"shard_tests: targeted filters ({len(filters)}) -> {', '.join(filters)}",
            file=sys.stderr,
        )
    else:
        index, total = parse_shard_spec(args.shard)
        all_names = discover_tests(args.mcpp)
        shards = partition_shards(all_names, total)
        shard_filters = [minimal_filters(shard) for shard in shards]
        verified = verify_partition(all_names, shard_filters)

        filters = shard_filters[index - 1]
        matched = verified[index - 1]
        cmdline_chars = sum(len(f) + 1 for f in filters)
        print(
            f"shard_tests: shard {index}/{total} -> {len(matched)}/{len(all_names)} tests "
            f"({len(filters)} filters, {cmdline_chars} chars)",
            file=sys.stderr,
        )

    passthrough = list(args.passthrough)
    if passthrough and passthrough[0] == "--":
        passthrough = passthrough[1:]

    cmd = build_test_command(
        args.mcpp,
        filters,
        toolchain=args.toolchain,
        features=args.features,
        message_format=args.message_format,
        strict=args.strict,
        passthrough=passthrough or None,
    )

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("wb") as out_file:
            result = subprocess.run(cmd, cwd=ROOT, stdout=out_file, check=False)
    else:
        result = subprocess.run(cmd, cwd=ROOT, check=False)

    if args.allow_nonzero and result.returncode != 0:
        print(
            f"shard_tests: ignoring exit code {result.returncode} (--allow-nonzero)",
            file=sys.stderr,
        )
        return 0
    return result.returncode


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    raw = list(sys.argv[1:] if argv is None else argv)
    passthrough: list[str] = []
    if "--" in raw:
        sep = raw.index("--")
        passthrough = raw[sep + 1 :]
        raw = raw[:sep]

    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)

    check_p = sub.add_parser("check", help="verify shard partition with mcpp --list")
    check_p.add_argument("--shards", type=int, default=2)
    check_p.add_argument("--mcpp", default="mcpp")
    check_p.set_defaults(func=cmd_check)

    run_p = sub.add_parser("run", help="run one compile-time shard via mcpp test")
    mode_group = run_p.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--shard", help="I/N (1 <= I <= N)")
    mode_group.add_argument(
        "--filters-json",
        help="JSON array of explicit mcpp test filters (e.g. '[\"json/\"]')",
    )
    run_p.add_argument("--mcpp", default="mcpp")
    run_p.add_argument("--toolchain")
    run_p.add_argument("--features")
    run_p.add_argument("--message-format")
    run_p.add_argument(
        "--strict",
        action="store_true",
        help="pass --strict to mcpp test",
    )
    run_p.add_argument("--output", help="write child stdout to this file")
    run_p.add_argument(
        "--allow-nonzero",
        action="store_true",
        help="exit 0 even if mcpp test returns non-zero",
    )
    run_p.set_defaults(func=cmd_run)

    args = parser.parse_args(raw)
    args.passthrough = passthrough
    return args


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
