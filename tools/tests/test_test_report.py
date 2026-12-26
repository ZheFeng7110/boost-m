"""tools/ci/test_report.py: parse and summarize mcpp test JSON streams."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ci"))

import test_report as tr


def ndjson(*records: dict) -> str:
    return "".join(json.dumps(r) + "\n" for r in records)


def run_reporter(
    text: str,
    *,
    title: str = "linux-gcc-x86_64 (group A)",
    annotations: bool = False,
    max_annotations: int = 50,
    repo_root: Path | None = None,
    summary_path: Path | None = None,
) -> tuple[tr.Reporter, str, str]:
    out = io.StringIO()
    err = io.StringIO()
    reporter = tr.Reporter(
        title=title,
        out=out,
        err=err,
        annotations=annotations,
        max_annotations=max_annotations,
        repo_root=repo_root or Path("/repo"),
    )
    for line in text.splitlines(keepends=True):
        reporter.feed_line(line)
    reporter.finish(summary_path=str(summary_path) if summary_path else None)
    return reporter, out.getvalue(), err.getvalue()


class TestReportTests(unittest.TestCase):
    def setUp(self) -> None:
        env_patch = mock.patch.dict(
            os.environ,
            {"GITHUB_STEP_SUMMARY": "", "GITHUB_ACTIONS": ""},
        )
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def test_mixed_protocol_and_l0_pass_with_summary(self):
        stream = ndjson(
            {"group_build": {"group": 0, "members": [""], "build_ms": 1500}},
            {
                "case": {
                    "member": "",
                    "test": "asio/api",
                    "id": "suite/a",
                    "event": "begin",
                    "t_ms": 1,
                }
            },
            {
                "case": {
                    "member": "",
                    "test": "asio/api",
                    "id": "suite/a",
                    "event": "end",
                    "status": "pass",
                    "duration_ms": 2,
                }
            },
            {
                "member": "",
                "test": "asio/api",
                "status": "pass",
                "exit_code": 0,
                "signal": None,
                "duration_ms": 120,
                "build_ms": 500,
                "protocol": 1,
                "cases": [
                    {"id": "suite/a", "status": "pass", "duration_ms": 2},
                    {
                        "id": "suite/b",
                        "status": "skip",
                        "duration_ms": 0,
                        "reason": "no ipv6",
                    },
                    {"id": "suite/c", "status": "xfail", "duration_ms": 1},
                ],
            },
            {
                "member": "",
                "test": "optional",
                "status": "pass",
                "exit_code": 0,
                "signal": None,
                "duration_ms": 40,
                "build_ms": 0,
                "protocol": None,
            },
            {
                "summary": {
                    "member": "",
                    "passed": 2,
                    "failed": 0,
                    "not_run": 0,
                    "built": 0,
                    "elapsed_ms": 2500,
                    "build_ms": 1500,
                    "run_ms": 1000,
                }
            },
        )
        with tempfile.TemporaryDirectory() as tmp:
            md_path = Path(tmp) / "summary.md"
            rep, out, err = run_reporter(stream, summary_path=md_path)
            md = md_path.read_text(encoding="utf-8")

        self.assertFalse(rep.has_failures())
        self.assertEqual(err, "")
        self.assertIn("PASS  asio/api  (3 cases: 1 pass, 1 skip, 1 xfail)", out)
        self.assertIn("build 500ms", out)
        self.assertIn("PASS  optional  40ms", out)
        self.assertIn("Programs: 2 passed, 0 failed (1 protocol)", out)
        self.assertIn("Cases:    3 total: 1 pass, 1 skip, 1 xfail", out)
        self.assertIn("Time:     elapsed 2.50s (build 1.50s, run 1.00s)", out)
        self.assertIn("### linux-gcc-x86_64 (group A)", md)
        self.assertIn("| Programs | 2 passed, 0 failed (1 protocol) |", md)
        self.assertIn("| Cases | 3 total (1 pass, 1 skip, 1 xfail) |", md)
        self.assertNotIn("**Failures:**", md)

    def test_protocol_failure_annotations_and_cap(self):
        stream = ndjson(
            {
                "member": "boost-m-tests-dll",
                "test": "examples",
                "status": "run_fail",
                "exit_code": 1,
                "signal": None,
                "duration_ms": 210,
                "protocol": 1,
                "cases": [
                    {
                        "id": "dll/load",
                        "status": "fail",
                        "duration_ms": 10,
                        "failures": [
                            {
                                "file": r"C:\work\boost-m\tests\dll\examples.cpp",
                                "line": 42,
                                "message": "100% mismatch, a:b\nnext",
                                "expected": 1,
                                "actual": 2,
                            },
                            {
                                "file": "/repo/tests/dll/examples.cpp",
                                "line": 55,
                                "message": "second failure",
                            },
                        ],
                    },
                    {
                        "id": "dll/unexpected_pass",
                        "status": "xpass",
                        "duration_ms": 5,
                        "failures": [],
                    },
                ],
                "missing": ["dll/missing_case"],
            }
        )
        rep, out, _ = run_reporter(
            stream,
            annotations=True,
            max_annotations=2,
            repo_root=Path(r"C:\work\boost-m"),
        )
        self.assertTrue(rep.has_failures())
        self.assertIn("RUN_FAIL     boost-m-tests-dll/examples (exit 1)", out)
        self.assertIn("[fail] dll/load", out)
        self.assertIn("expected: 1", out)
        self.assertIn("actual:   2", out)
        self.assertIn("[xpass] dll/unexpected_pass", out)
        self.assertIn("[missing] dll/missing_case", out)
        # First annotation: stripped root, POSIX slashes, escaped % , : \n.
        self.assertIn(
            "::error file=tests/dll/examples.cpp,line=42,"
            "title=boost-m-tests-dll/examples [fail]::"
            "dll/load: 100%25 mismatch, a:b%0Anext",
            out,
        )
        # Cap at 2 annotations -> 2 suppressed (xpass + missing).
        self.assertEqual(rep.annotation_count, 2)
        self.assertEqual(rep.suppressed_annotations, 2)
        self.assertIn("suppressed 2 additional failure annotations", out)

    def test_annotation_property_escaping(self):
        stream = ndjson(
            {
                "member": "",
                "test": "a,b:c",
                "status": "run_fail",
                "exit_code": 1,
                "protocol": 1,
                "cases": [
                    {
                        "id": "id1",
                        "status": "fail",
                        "failures": [
                            {
                                "file": "/repo/tests/dir,1/f:2.cpp",
                                "line": 7,
                                "message": "boom",
                            }
                        ],
                    }
                ],
            }
        )
        _, out, _ = run_reporter(stream, annotations=True, repo_root=Path("/repo"))
        self.assertIn(
            "::error file=tests/dir%2C1/f%3A2.cpp,line=7,"
            "title=a%2Cb%3Ac [fail]::id1: boom",
            out,
        )

    def test_crash_timeout_and_interrupted_stream(self):
        stream = ndjson(
            {
                "case": {
                    "member": "",
                    "test": "math/doc_numerics",
                    "id": "doc/naive_monte_carlo",
                    "event": "begin",
                    "t_ms": 10,
                }
            },
            {
                "member": "",
                "test": "math/doc_numerics",
                "status": "run_fail",
                "exit_code": -11,
                "signal": 11,
                "timed_out": True,
                "duration_ms": 300_000,
                "protocol": 1,
                "cases": [],
            },
            {
                "case": {
                    "member": "",
                    "test": "asio/network_http",
                    "id": "http/hang",
                    "event": "begin",
                    "t_ms": 50,
                }
            },
        )
        rep, out, _ = run_reporter(stream, annotations=True)
        self.assertTrue(rep.has_failures())
        self.assertIn(
            "RUN_FAIL     math/doc_numerics (timed out, signal 11, exit -11)", out
        )
        self.assertIn(
            "[incomplete] doc/naive_monte_carlo: incomplete (crashed or timed out before end)",
            out,
        )
        self.assertIn("Incomplete cases (stream interrupted before end):", out)
        self.assertIn("asio/network_http: http/hang", out)
        self.assertIn("started without end (stream interrupted)", out)
        self.assertEqual(rep.incomplete_total, 2)

    def test_package_error_without_program_records(self):
        stream = ndjson(
            {"error": "package", "compile_output": "dep.cpp:5: error\nmissing header\n"}
        )
        with tempfile.TemporaryDirectory() as tmp:
            md_path = Path(tmp) / "summary.md"
            rep, out, err = run_reporter(stream, annotations=True, summary_path=md_path)
            md = md_path.read_text(encoding="utf-8")

        self.assertTrue(rep.has_failures())
        self.assertEqual(err, "")
        self.assertEqual(rep.annotation_count, 1)
        self.assertIn("dep.cpp:5: error%0Amissing header", out)
        for summary in (out.split("=== Test report")[-1], md):
            self.assertNotIn("no JSON test records", summary)
            self.assertIn("Package builds", summary)
            self.assertIn("1 failed", summary)
            self.assertIn("dep.cpp:5: error", summary)
            self.assertIn("missing header", summary)

    def test_member_package_error_keeps_program_counts_separate(self):
        stream = ndjson(
            {"test": "demo", "status": "pass"},
            {"error": "package", "member": "tests/dll", "compile_output": ""},
        )
        rep, out, _ = run_reporter(stream, annotations=True)
        self.assertTrue(rep.has_failures())
        self.assertIn("Programs: 1 passed, 0 failed", out)
        self.assertIn("Package builds: 1 failed", out)
        self.assertIn("tests/dll", out)
        self.assertEqual(rep.annotation_count, 1)

    def test_built_programs_without_runs(self):
        stream = ndjson(
            {"test": "demo", "status": "built", "build_ms": 42, "duration_ms": 0},
            {"test": "list", "status": "built", "protocol": 1, "listed": [{"id": "a"}]},
        )
        with tempfile.TemporaryDirectory() as tmp:
            md_path = Path(tmp) / "summary.md"
            rep, out, err = run_reporter(stream, annotations=True, summary_path=md_path)
            md = md_path.read_text(encoding="utf-8")

        self.assertFalse(rep.has_failures())
        self.assertEqual(err, "")
        self.assertIn("BUILT  demo", out)
        self.assertIn("build 42ms", out)
        self.assertIn("BUILT  list", out)
        self.assertNotIn("::error", out)
        self.assertNotIn("Failed tests:", out)
        self.assertNotIn("**Failures:**", md)
        for summary in (out, md):
            self.assertIn("0 passed, 0 failed, 2 built", summary)

    def test_built_does_not_hide_incomplete_cases_or_not_run(self):
        stream = ndjson(
            {"case": {"test": "demo", "event": "begin", "id": "unfinished"}},
            {"test": "demo", "status": "built"},
            {"test": "other", "status": "not_run"},
        )
        rep, out, _ = run_reporter(stream, annotations=True)
        self.assertTrue(rep.has_failures())
        self.assertIn("unfinished: incomplete", out)
        self.assertIn("not_run: other", out)
        self.assertEqual(rep.annotation_count, 2)

    def test_compile_fail_l0_run_fail_and_not_run(self):
        stream = ndjson(
            {
                "member": "",
                "test": "broken",
                "status": "compile_fail",
                "exit_code": 1,
                "duration_ms": 300,
                "protocol": None,
                "compile_output": "error: expected ';'\nline 2\n",
            },
            {
                "member": "",
                "test": "l0_fail",
                "status": "run_fail",
                "exit_code": 2,
                "duration_ms": 50,
                "protocol": None,
                "run_output": "assertion failed\n",
            },
            {
                "member": "",
                "test": "skipped_prog",
                "status": "not_run",
                "exit_code": 0,
                "duration_ms": 0,
                "reason": "dependency failed",
                "protocol": None,
            },
        )
        rep, out, _ = run_reporter(stream)
        self.assertTrue(rep.has_failures())
        self.assertIn("COMPILE_FAIL broken (exit 1)", out)
        self.assertIn("error: expected ';'", out)
        self.assertIn("RUN_FAIL     l0_fail (exit 2)", out)
        self.assertIn("assertion failed", out)
        self.assertIn("NOT_RUN      skipped_prog (dependency failed)", out)
        self.assertIn("Programs: 0 passed, 2 failed, 1 not_run (0 protocol)", out)

    def test_save_verbatim_non_json_envelope_empty_and_fail_on_error(self):
        raw = (
            "warning: noisy line\n"
            + json.dumps(
                {
                    "kind": "mcpp.usage",
                    "diagnostics": [
                        {
                            "severity": "error",
                            "code": "MCPP_USAGE_UNKNOWN_OPTION",
                            "message": "unknown option: --bad",
                        }
                    ],
                }
            )
            + "\n"
            + json.dumps(
                {
                    "member": "",
                    "test": "bad",
                    "status": "run_fail",
                    "exit_code": 1,
                    "protocol": None,
                }
            )
            + "\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.ndjson"
            saved = Path(tmp) / "sub" / "saved.ndjson"
            summary = Path(tmp) / "summary.md"
            fail_summary = Path(tmp) / "fail-summary.md"
            inp.write_text(raw, encoding="utf-8")

            orig_stdout, orig_stderr = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
            try:
                rc_default = tr.main(
                    [
                        str(inp),
                        "--save",
                        str(saved),
                        "--summary",
                        str(summary),
                        "--no-annotations",
                    ]
                )
                err_text = sys.stderr.getvalue()
                rc_fail = tr.main(
                    [
                        str(inp),
                        "--fail-on-error",
                        "--summary",
                        str(fail_summary),
                        "--no-annotations",
                    ]
                )
            finally:
                sys.stdout, sys.stderr = orig_stdout, orig_stderr

            self.assertEqual(rc_default, 0)
            self.assertEqual(rc_fail, 1)
            self.assertEqual(saved.read_text(encoding="utf-8"), raw)
            self.assertIn("warning: noisy line", err_text)
            self.assertIn(
                "error [MCPP_USAGE_UNKNOWN_OPTION]: unknown option: --bad", err_text
            )
            self.assertIn("0 passed, 1 failed", summary.read_text(encoding="utf-8"))
            self.assertIn(
                "0 passed, 1 failed", fail_summary.read_text(encoding="utf-8")
            )

        rep_empty, out_empty, err_empty = run_reporter("")
        self.assertFalse(rep_empty.has_failures())
        self.assertEqual(err_empty, "")
        self.assertIn("(no JSON test records received)", out_empty)

    def test_main_summary_env_fallback_and_explicit_override(self):
        raw = ndjson(
            {
                "member": "",
                "test": "demo",
                "status": "pass",
                "exit_code": 0,
                "duration_ms": 10,
                "protocol": None,
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            inp = Path(tmp) / "in.ndjson"
            env_summary = Path(tmp) / "env-summary.md"
            explicit_summary = Path(tmp) / "explicit-summary.md"
            inp.write_text(raw, encoding="utf-8")

            orig_stdout, orig_stderr = sys.stdout, sys.stderr
            sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
            try:
                with mock.patch.dict(
                    os.environ, {"GITHUB_STEP_SUMMARY": str(env_summary)}
                ):
                    rc_override = tr.main(
                        [
                            str(inp),
                            "--summary",
                            str(explicit_summary),
                            "--no-annotations",
                        ]
                    )
                    self.assertFalse(env_summary.exists())
                    self.assertIn(
                        "1 passed, 0 failed",
                        explicit_summary.read_text(encoding="utf-8"),
                    )

                    rc_disabled = tr.main(
                        [str(inp), "--summary", "", "--no-annotations"]
                    )
                    self.assertFalse(env_summary.exists())

                    rc_env = tr.main([str(inp), "--no-annotations"])
                    self.assertIn(
                        "1 passed, 0 failed",
                        env_summary.read_text(encoding="utf-8"),
                    )
            finally:
                sys.stdout, sys.stderr = orig_stdout, orig_stderr

            self.assertEqual(rc_override, 0)
            self.assertEqual(rc_disabled, 0)
            self.assertEqual(rc_env, 0)


if __name__ == "__main__":
    unittest.main()
