#!/usr/bin/env python3
"""Summarize `mcpp test --message-format json` NDJSON streams for CI logs.

Reads one or more NDJSON files (or stdin when no files are given), prints one
concise status line per completed test program with case-level breakdowns for
protocol tests, expands failing/incomplete cases with their source locations,
emits GitHub Actions ``::error`` annotations on failure, and optionally saves
the raw NDJSON stream verbatim and appends a Markdown summary.

Usage:
    mcpp test --message-format json | python3 tools/ci/test_report.py \
        --title "linux-gcc-x86_64 (group A)" \
        --save .tmp/test-reports/root-group-A.ndjson
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

ROOT = Path(__file__).resolve().parents[2]
_CASE_STATUS_ORDER = ("pass", "fail", "skip", "xfail", "xpass", "invalid")
_OUTPUT_TAIL_LINES = 200


def _reconfigure_streams() -> None:
    """Force UTF-8 with replacement on stdio (avoids cp1252 issues on Windows)."""
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def _fmt_ms(ms: float | None) -> str:
    if ms is None:
        return "-"
    val = float(ms)
    if val >= 60_000:
        minutes = int(val // 60_000)
        secs = (val % 60_000) / 1000.0
        return f"{minutes}m{secs:04.1f}s"
    if val >= 1000:
        return f"{val / 1000.0:.2f}s"
    if val >= 10 or val == int(val):
        return f"{round(val)}ms"
    return f"{val:.1f}ms"


def _escape_data(text: str) -> str:
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_prop(text: str) -> str:
    return _escape_data(text).replace(":", "%3A").replace(",", "%2C")


def _normalize_path(path: str, repo_root: Path = ROOT) -> str:
    """Convert path separators to POSIX and strip repo root prefix if inside it."""
    norm = path.replace("\\", "/")
    root_norm = str(repo_root).replace("\\", "/").rstrip("/")
    prefix = root_norm + "/"
    if norm.startswith(prefix):
        return norm[len(prefix) :]
    # Case-insensitive fallback for Windows drive letters / paths.
    if norm.lower().startswith(prefix.lower()):
        return norm[len(prefix) :]
    return norm


def _tail_lines(text: str, limit: int = _OUTPUT_TAIL_LINES) -> list[str]:
    lines = text.splitlines()
    if len(lines) <= limit:
        return lines
    skipped = len(lines) - limit
    return [f"... ({skipped} earlier lines omitted)"] + lines[-limit:]


def _format_case_counts(counts: Counter[str]) -> str:
    parts = [f"{counts[k]} {k}" for k in _CASE_STATUS_ORDER if counts[k]]
    for k in sorted(counts):
        if k not in _CASE_STATUS_ORDER and counts[k]:
            parts.append(f"{counts[k]} {k}")
    return ", ".join(parts)


@dataclass
class FailureDetail:
    label: str
    status: str
    detail: str
    cases: list[str] = field(default_factory=list)


class Reporter:
    def __init__(
        self,
        *,
        title: str = "",
        out: IO[str],
        err: IO[str],
        annotations: bool = False,
        max_annotations: int = 50,
        repo_root: Path = ROOT,
    ) -> None:
        self.title = title
        self.out = out
        self.err = err
        self.annotations = annotations
        self.max_annotations = max_annotations
        self.repo_root = repo_root

        self.in_flight: dict[tuple[str, str], list[str]] = {}
        self.program_counts: Counter[str] = Counter()
        self.protocol_programs = 0
        self.case_counts: Counter[str] = Counter()
        self.total_cases = 0
        self.durations: list[tuple[float, str]] = []
        self.summaries: list[dict] = []
        self.failures: list[FailureDetail] = []
        self.package_failures: list[tuple[str, list[str]]] = []
        self.incomplete_total = 0
        self.annotation_count = 0
        self.suppressed_annotations = 0
        self.records_seen = 0

    def _emit_annotation(
        self,
        *,
        title: str,
        message: str,
        file: str = "",
        line: int = 0,
    ) -> None:
        if not self.annotations:
            return
        if self.annotation_count >= self.max_annotations:
            self.suppressed_annotations += 1
            return
        props = []
        if file and line > 0:
            rel = _normalize_path(file, self.repo_root)
            props.append(f"file={_escape_prop(rel)}")
            props.append(f"line={int(line)}")
        props.append(f"title={_escape_prop(title)}")
        self.out.write(f"::error {','.join(props)}::{_escape_data(message)}\n")
        self.annotation_count += 1

    def feed_line(self, raw: str) -> None:
        stripped = raw.strip()
        if not stripped:
            return
        if not stripped.startswith("{"):
            self.err.write(raw if raw.endswith("\n") else raw + "\n")
            return
        try:
            rec = json.loads(stripped)
        except json.JSONDecodeError:
            self.err.write(raw if raw.endswith("\n") else raw + "\n")
            return
        if not isinstance(rec, dict):
            self.err.write(raw if raw.endswith("\n") else raw + "\n")
            return

        if "case" in rec and isinstance(rec["case"], dict):
            self._handle_case_event(rec["case"])
        elif "group_build" in rec:
            return
        elif "summary" in rec and isinstance(rec["summary"], dict):
            self.records_seen += 1
            self.summaries.append(rec["summary"])
        elif "kind" in rec:
            self._handle_envelope(rec)
        elif rec.get("error") == "package":
            self.records_seen += 1
            label = str(rec.get("member") or "root package")
            diagnostics = _tail_lines(str(rec.get("compile_output") or ""))
            self.package_failures.append((label, diagnostics))
            self._emit_annotation(
                title=f"{label} [package build failed]",
                message="\n".join(diagnostics) or "Package build failed",
            )
        elif "status" in rec and "test" in rec:
            self.records_seen += 1
            self._handle_program(rec)
        else:
            self.err.write(raw if raw.endswith("\n") else raw + "\n")

    def _handle_case_event(self, ev: dict) -> None:
        key = (str(ev.get("member", "")), str(ev.get("test", "")))
        case_id = str(ev.get("id", ""))
        event = ev.get("event")
        if event == "begin" and case_id:
            active = self.in_flight.setdefault(key, [])
            if case_id not in active:
                active.append(case_id)
        elif event == "end" and case_id:
            active = self.in_flight.get(key)
            if active and case_id in active:
                active.remove(case_id)
                if not active:
                    del self.in_flight[key]

    def _handle_envelope(self, rec: dict) -> None:
        diags = rec.get("diagnostics")
        if isinstance(diags, list):
            for d in diags:
                if not isinstance(d, dict):
                    continue
                sev = d.get("severity", "error")
                code = d.get("code", "")
                msg = d.get("message", "")
                prefix = f"{sev} [{code}]" if code else str(sev)
                self.err.write(f"{prefix}: {msg}\n")

    def _handle_program(self, rec: dict) -> None:
        member = str(rec.get("member", ""))
        test = str(rec.get("test", ""))
        key = (member, test)
        label = f"{member}/{test}" if member else test
        status = str(rec.get("status", ""))
        duration_ms = rec.get("duration_ms")
        build_ms = rec.get("build_ms")
        protocol = rec.get("protocol")
        cases = rec.get("cases")
        is_protocol = protocol is not None and isinstance(cases, list)

        incomplete = self.in_flight.pop(key, [])
        self.program_counts[status] += 1
        timing = _fmt_ms(duration_ms)
        if build_ms and float(build_ms) > 0:
            timing += f" (build {_fmt_ms(build_ms)})"

        if status == "built" and not incomplete:
            self.out.write(f"BUILT  {label}  {timing}\n")
            return

        if duration_ms is not None:
            self.durations.append((float(duration_ms), label))

        prog_case_counts: Counter[str] = Counter()
        if is_protocol:
            self.protocol_programs += 1
            for c in cases:
                if not isinstance(c, dict):
                    continue
                c_status = str(c.get("status", "invalid"))
                prog_case_counts[c_status] += 1
                self.case_counts[c_status] += 1
                self.total_cases += 1

        if status == "pass" and not incomplete:
            if is_protocol:
                breakdown = _format_case_counts(prog_case_counts)
                suffix = f": {breakdown}" if breakdown else ""
                self.out.write(
                    f"PASS  {label}  ({len(cases)} cases{suffix})  {timing}\n"
                )
            else:
                self.out.write(f"PASS  {label}  {timing}\n")
            return

        # Non-passing or incomplete program.
        meta_parts: list[str] = []
        if rec.get("timed_out"):
            meta_parts.append("timed out")
        if rec.get("signal") is not None:
            meta_parts.append(f"signal {rec['signal']}")
        if status in ("run_fail", "compile_fail") and rec.get("exit_code") is not None:
            meta_parts.append(f"exit {rec['exit_code']}")
        reason = str(rec.get("reason", "") or "")
        if reason:
            meta_parts.append(reason)
        meta = f" ({', '.join(meta_parts)})" if meta_parts else ""
        tag = status.upper()
        self.out.write(f"{tag:12s} {label}{meta}  {timing}\n")

        detail_lines: list[str] = []
        failed_case_ids: set[str] = set()
        has_structured_failure = False

        if is_protocol:
            for c in cases:
                if not isinstance(c, dict):
                    continue
                c_status = str(c.get("status", "invalid"))
                if c_status in ("pass", "skip", "xfail"):
                    continue
                has_structured_failure = True
                cid = str(c.get("id", "<unknown>"))
                failed_case_ids.add(cid)
                c_reason = str(c.get("reason", "") or "")
                c_line = f"  [{c_status}] {cid}"
                if c_reason:
                    c_line += f": {c_reason}"
                self.out.write(c_line + "\n")
                detail_lines.append(f"`{cid}` ({c_status})")

                c_failures = c.get("failures")
                if isinstance(c_failures, list) and c_failures:
                    for f in c_failures:
                        if not isinstance(f, dict):
                            continue
                        f_file = str(f.get("file", "") or "")
                        f_line = int(f.get("line", 0) or 0)
                        f_msg = str(f.get("message", "") or "")
                        loc = ""
                        if f_file and f_line > 0:
                            loc = (
                                f"{_normalize_path(f_file, self.repo_root)}:{f_line}: "
                            )
                        elif f_file:
                            loc = f"{_normalize_path(f_file, self.repo_root)}: "
                        self.out.write(f"    {loc}{f_msg}\n")
                        if "expected" in f or "actual" in f:
                            self.out.write(
                                f"      expected: {f.get('expected')!r}\n"
                                f"      actual:   {f.get('actual')!r}\n"
                            )
                        ann_msg = f"{cid}: {f_msg}" if f_msg else f"{cid} ({c_status})"
                        self._emit_annotation(
                            title=f"{label} [{c_status}]",
                            message=ann_msg,
                            file=f_file,
                            line=f_line,
                        )
                else:
                    ann_msg = (
                        f"{cid}: {c_reason}" if c_reason else f"{cid} ({c_status})"
                    )
                    self._emit_annotation(
                        title=f"{label} [{c_status}]",
                        message=ann_msg,
                    )

        for cid in incomplete:
            if cid in failed_case_ids:
                continue
            has_structured_failure = True
            self.incomplete_total += 1
            msg = f"{cid}: incomplete (crashed or timed out before end)"
            self.out.write(f"  [incomplete] {msg}\n")
            detail_lines.append(f"`{cid}` (incomplete)")
            self._emit_annotation(
                title=f"{label} [incomplete]",
                message=msg,
            )

        missing = rec.get("missing")
        if isinstance(missing, list) and missing:
            has_structured_failure = True
            for mid in missing:
                self.out.write(f"  [missing] {mid}\n")
                detail_lines.append(f"`{mid}` (missing)")
                self._emit_annotation(
                    title=f"{label} [missing]",
                    message=f"missing case: {mid}",
                )

        if status == "compile_fail":
            compile_out = str(rec.get("compile_output", "") or "")
            if compile_out:
                self.out.write("  --- compile output ---\n")
                for line in _tail_lines(compile_out):
                    self.out.write(f"  {line}\n")
        elif status == "run_fail" and not has_structured_failure:
            run_out = str(rec.get("run_output", "") or "")
            if run_out:
                self.out.write("  --- run output ---\n")
                for line in _tail_lines(run_out):
                    self.out.write(f"  {line}\n")

        if not has_structured_failure:
            summary_msg = f"{label}: {status}"
            if meta_parts:
                summary_msg += f" ({', '.join(meta_parts)})"
            self._emit_annotation(
                title=f"{label} [{status}]",
                message=summary_msg,
            )

        self.failures.append(
            FailureDetail(
                label=label,
                status=status,
                detail=", ".join(meta_parts),
                cases=detail_lines,
            )
        )

    def has_failures(self) -> bool:
        return bool(self.package_failures or self.failures or self.in_flight)

    def _leftover_incomplete(self) -> list[tuple[str, str]]:
        items: list[tuple[str, str]] = []
        for (member, test), cids in self.in_flight.items():
            label = f"{member}/{test}" if member else test
            for cid in cids:
                items.append((label, cid))
        return items

    def _timing_totals(self) -> tuple[float, float, float] | None:
        if not self.summaries:
            return None
        elapsed = sum(float(s.get("elapsed_ms", 0) or 0) for s in self.summaries)
        run_ms = sum(float(s.get("run_ms", 0) or 0) for s in self.summaries)
        # Deduplicate build_ms by build_group when present.
        seen_groups: set = set()
        build_ms = 0.0
        for s in self.summaries:
            group = s.get("build_group")
            if group is not None:
                if group in seen_groups:
                    continue
                seen_groups.add(group)
            build_ms += float(s.get("build_ms", 0) or 0)
        return elapsed, build_ms, run_ms

    def finish(self, summary_path: str | None = None) -> None:
        leftover = self._leftover_incomplete()
        if leftover:
            for label, cid in leftover:
                self.incomplete_total += 1
                self._emit_annotation(
                    title=f"{label} [incomplete]",
                    message=f"{cid}: started without end (stream interrupted)",
                )

        if self.suppressed_annotations:
            self.out.write(
                f"::notice::suppressed {self.suppressed_annotations} additional "
                f"failure annotations (limit {self.max_annotations})\n"
            )

        heading = (
            f"=== Test report: {self.title} ==="
            if self.title
            else "=== Test report ==="
        )
        self.out.write(f"\n{heading}\n")

        if self.records_seen == 0 and not leftover:
            self.out.write("(no JSON test records received)\n")
        else:
            prog_parts = [
                f"{self.program_counts['pass']} passed",
                f"{self.program_counts['run_fail'] + self.program_counts['compile_fail']} failed",
            ]
            if self.program_counts["not_run"]:
                prog_parts.append(f"{self.program_counts['not_run']} not_run")
            if self.program_counts["built"]:
                prog_parts.append(f"{self.program_counts['built']} built")
            for k in sorted(self.program_counts):
                if k not in ("pass", "run_fail", "compile_fail", "not_run", "built"):
                    prog_parts.append(f"{self.program_counts[k]} {k}")
            self.out.write(
                f"Programs: {', '.join(prog_parts)} "
                f"({self.protocol_programs} protocol)\n"
            )

            case_summary = _format_case_counts(self.case_counts)
            if self.total_cases or self.incomplete_total:
                extra = (
                    f", {self.incomplete_total} incomplete"
                    if self.incomplete_total
                    else ""
                )
                body = f": {case_summary}" if case_summary else ""
                self.out.write(f"Cases:    {self.total_cases} total{body}{extra}\n")

            totals = self._timing_totals()
            if totals is not None:
                elapsed, build_ms, run_ms = totals
                self.out.write(
                    f"Time:     elapsed {_fmt_ms(elapsed)} "
                    f"(build {_fmt_ms(build_ms)}, run {_fmt_ms(run_ms)})\n"
                )

            if self.durations:
                self.out.write("Slowest tests:\n")
                for dur, label in sorted(self.durations, reverse=True)[:5]:
                    self.out.write(f"  {_fmt_ms(dur):>8s}  {label}\n")

            if leftover:
                self.out.write("Incomplete cases (stream interrupted before end):\n")
                for label, cid in leftover:
                    self.out.write(f"  {label}: {cid}\n")

            if self.package_failures:
                self.out.write(f"Package builds: {len(self.package_failures)} failed\n")
                for label, diagnostics in self.package_failures:
                    self.out.write(f"  {label}\n")
                    for line in diagnostics:
                        self.out.write(f"    {line}\n")

            if self.failures:
                self.out.write("Failed tests:\n")
                for f in self.failures:
                    extra = f" ({f.detail})" if f.detail else ""
                    self.out.write(f"  {f.status}: {f.label}{extra}\n")
                    for c in f.cases:
                        self.out.write(f"    - {c}\n")

        if summary_path:
            self._append_markdown_summary(Path(summary_path), leftover)

    def _append_markdown_summary(
        self, path: Path, leftover: list[tuple[str, str]]
    ) -> None:
        heading = f"### {self.title}" if self.title else "### Test report"
        lines = [heading, ""]
        if self.records_seen == 0 and not leftover:
            lines.append("_(no JSON test records received)_")
            lines.append("")
        else:
            failed_programs = (
                self.program_counts["run_fail"] + self.program_counts["compile_fail"]
            )
            prog_text = (
                f"{self.program_counts['pass']} passed, {failed_programs} failed"
            )
            if self.program_counts["not_run"]:
                prog_text += f", {self.program_counts['not_run']} not_run"
            if self.program_counts["built"]:
                prog_text += f", {self.program_counts['built']} built"
            prog_text += f" ({self.protocol_programs} protocol)"

            case_summary = _format_case_counts(self.case_counts)
            case_text = f"{self.total_cases} total"
            if case_summary:
                case_text += f" ({case_summary})"
            if self.incomplete_total:
                case_text += f", {self.incomplete_total} incomplete"

            lines += [
                "| Metric | Value |",
                "| --- | --- |",
                f"| Programs | {prog_text} |",
                f"| Cases | {case_text} |",
            ]
            if self.package_failures:
                lines.append(
                    f"| Package builds | {len(self.package_failures)} failed |"
                )
            totals = self._timing_totals()
            if totals is not None:
                elapsed, build_ms, run_ms = totals
                lines.append(
                    f"| Time | elapsed {_fmt_ms(elapsed)} "
                    f"(build {_fmt_ms(build_ms)}, run {_fmt_ms(run_ms)}) |"
                )
            lines.append("")

            if self.has_failures():
                lines.append("**Failures:**")
                lines.append("")
                for label, diagnostics in self.package_failures:
                    lines.append(f"- `{label}` — package build failed")
                    if diagnostics:
                        lines.append("")
                        lines.extend(f"      {line}" for line in diagnostics)
                        lines.append("")
                for f in self.failures:
                    extra = f" ({f.detail})" if f.detail else ""
                    lines.append(f"- `{f.label}` — {f.status}{extra}")
                    for c in f.cases:
                        lines.append(f"  - {c}")
                for label, cid in leftover:
                    lines.append(
                        f"- `{label}` — `{cid}` (incomplete; stream interrupted)"
                    )
                lines.append("")

        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    _reconfigure_streams()
    ap = argparse.ArgumentParser(
        description="Summarize `mcpp test --message-format json` NDJSON streams."
    )
    ap.add_argument(
        "files",
        nargs="*",
        help="NDJSON input file(s); reads stdin when omitted",
    )
    ap.add_argument(
        "--title", default="", help="heading for console/Markdown summaries"
    )
    ap.add_argument(
        "--save",
        metavar="PATH",
        help="write every raw input line verbatim to PATH",
    )
    ap.add_argument(
        "--summary",
        metavar="PATH",
        help="append Markdown summary to PATH (defaults to $GITHUB_STEP_SUMMARY)",
    )
    ann_group = ap.add_mutually_exclusive_group()
    ann_group.add_argument(
        "--annotations",
        dest="annotations",
        action="store_true",
        default=None,
        help="emit GitHub Actions ::error annotations",
    )
    ann_group.add_argument(
        "--no-annotations",
        dest="annotations",
        action="store_false",
        help="disable GitHub Actions ::error annotations",
    )
    ap.add_argument(
        "--max-annotations",
        type=int,
        default=50,
        help="maximum number of ::error annotations to emit (default: 50)",
    )
    ap.add_argument(
        "--fail-on-error",
        action="store_true",
        help="exit 1 on package build errors, failed tests or incomplete cases",
    )
    args = ap.parse_args(argv)

    annotations = (
        args.annotations
        if args.annotations is not None
        else os.environ.get("GITHUB_ACTIONS") == "true"
    )
    summary_path = args.summary
    if summary_path is None:
        env_summary = os.environ.get("GITHUB_STEP_SUMMARY", "")
        summary_path = env_summary or None

    reporter = Reporter(
        title=args.title,
        out=sys.stdout,
        err=sys.stderr,
        annotations=annotations,
        max_annotations=args.max_annotations,
    )

    save_fh: IO[str] | None = None
    try:
        if args.save:
            save_path = Path(args.save)
            save_path.parent.mkdir(parents=True, exist_ok=True)
            save_fh = save_path.open("w", encoding="utf-8", newline="")

        def process_stream(stream: IO[str]) -> None:
            for line in stream:
                if save_fh is not None:
                    save_fh.write(line)
                    save_fh.flush()
                reporter.feed_line(line)

        if args.files:
            for f in args.files:
                with Path(f).open("r", encoding="utf-8", errors="replace") as fh:
                    process_stream(fh)
        else:
            process_stream(sys.stdin)
    finally:
        if save_fh is not None:
            save_fh.close()

    reporter.finish(summary_path=summary_path)
    if args.fail_on_error and reporter.has_failures():
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
