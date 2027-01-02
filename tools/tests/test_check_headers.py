import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ci import check_headers as ch


def _make_repo(tmp: Path, manifest_text: str) -> Path:
    (tmp / "port" / "include" / "mwrap" / "boost").mkdir(parents=True)
    (tmp / "port" / "include" / "mwrap" / "boost" / "macros.hpp").write_text(
        "#pragma once\n", encoding="utf-8"
    )
    (tmp / "upstream" / "boost" / "boost").mkdir(parents=True)
    (tmp / "upstream" / "boost" / "boost" / "version.hpp").write_text(
        "#pragma once\n", encoding="utf-8"
    )
    (tmp / "upstream" / "boost" / "libs" / "log" / "src").mkdir(parents=True)
    (tmp / "upstream" / "boost" / "libs" / "log" / "src" / "bit_tools.hpp").write_text(
        "#pragma once\n", encoding="utf-8"
    )
    (tmp / "mcpp.toml").write_text(manifest_text, encoding="utf-8")
    return tmp


VALID_MANIFEST = """\
[build]
include_dirs = [
    "port/include",
    "upstream/boost",
    "upstream/boost/libs/log/src",
]
private_include_dirs = [
    "upstream/boost/libs/log/src",
]
"""


class CheckHeadersTests(unittest.TestCase):
    def test_real_repo_passes(self):
        errors = ch.check_headers()
        self.assertEqual(errors, [])

    def test_valid_synthetic_repo_passes(self):
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), VALID_MANIFEST)
            self.assertEqual(ch.check_headers(root), [])

    def test_leaked_internal_include_dir_fails(self):
        manifest = """\
[build]
include_dirs = [
    "port/include",
    "upstream/boost",
    "upstream/boost/libs/log/src",
]
private_include_dirs = []
"""
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), manifest)
            errors = ch.check_headers(root)
            self.assertTrue(
                any("internal directory" in e and "libs/log/src" in e for e in errors),
                errors,
            )

    def test_dangling_private_include_dir_fails(self):
        manifest = """\
[build]
include_dirs = ["port/include", "upstream/boost"]
private_include_dirs = ["upstream/boost/libs/log/src"]
"""
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), manifest)
            errors = ch.check_headers(root)
            self.assertTrue(
                any("not listed in include_dirs" in e for e in errors), errors
            )

    def test_shadowed_standard_header_and_system_dir_fail(self):
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), VALID_MANIFEST)
            (root / "port" / "include" / "vector").write_text("", encoding="utf-8")
            (root / "port" / "include" / "sys").mkdir()
            (root / "port" / "include" / "sys" / "stat.h").write_text(
                "", encoding="utf-8"
            )
            errors = ch.check_headers(root)
            self.assertTrue(
                any("vector" in e and "shadows" in e for e in errors), errors
            )
            self.assertTrue(
                any("sys/" in e and "system include prefix" in e for e in errors),
                errors,
            )

    def test_unnamespaced_top_level_header_fails(self):
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), VALID_MANIFEST)
            (root / "port" / "include" / "custom_leak.hpp").write_text(
                "#pragma once\n", encoding="utf-8"
            )
            errors = ch.check_headers(root)
            self.assertTrue(
                any("unnamespaced top-level header" in e for e in errors), errors
            )

    def test_case_insensitive_collision_across_public_dirs_fails(self):
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), VALID_MANIFEST)
            (root / "port" / "include" / "boost").mkdir(parents=True)
            (root / "port" / "include" / "boost" / "Version.hpp").write_text(
                "#pragma once\n", encoding="utf-8"
            )
            errors = ch.check_headers(root)
            self.assertTrue(any("collides" in e for e in errors), errors)

    def test_compile_commands_detects_private_dir_leak_to_consumer(self):
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), VALID_MANIFEST)
            (root / "upstream" / "boost" / "libs" / "log" / "src" / "posix").mkdir(
                parents=True
            )
            cc_dir = root / "examples" / "target" / "x86_64-linux-gnu" / "abc123"
            cc_dir.mkdir(parents=True)
            cc_file = cc_dir / "compile_commands.json"
            private_abs = str((root / "upstream/boost/libs/log/src").resolve())
            private_sub = str((root / "upstream/boost/libs/log/src/posix").resolve())
            public_abs = str((root / "upstream/boost").resolve())
            cc_file.write_text(
                json.dumps(
                    [
                        {
                            "directory": str(root / "examples"),
                            "file": str(
                                root / "examples" / "basic" / "src" / "main.cpp"
                            ),
                            "arguments": [
                                "clang++",
                                "-isystem",
                                public_abs,
                                "-isystem",
                                private_abs,
                                "-I",
                                private_sub,
                                "-c",
                                "main.cpp",
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            errors = ch.check_headers(root, compile_commands=[root / "examples"])
            self.assertTrue(any("leaked via -isystem" in e for e in errors), errors)
            self.assertTrue(
                any("leaked to consumer" in e and "posix" in e for e in errors),
                errors,
            )

    def test_compile_commands_clean_consumer_passes(self):
        with tempfile.TemporaryDirectory() as td:
            root = _make_repo(Path(td), VALID_MANIFEST)
            cc_dir = root / "examples" / "target" / "x86_64-linux-gnu" / "abc123"
            cc_dir.mkdir(parents=True)
            cc_file = cc_dir / "compile_commands.json"
            public_abs = str((root / "upstream/boost").resolve())
            port_abs = str((root / "port/include").resolve())
            cc_file.write_text(
                json.dumps(
                    [
                        {
                            "directory": str(root / "examples"),
                            "file": str(
                                root / "examples" / "basic" / "src" / "main.cpp"
                            ),
                            "arguments": [
                                "clang++",
                                "-isystem",
                                port_abs,
                                "-isystem",
                                public_abs,
                                "-c",
                                "main.cpp",
                            ],
                        }
                    ]
                ),
                encoding="utf-8",
            )
            errors = ch.check_headers(root, compile_commands=[root / "examples"])
            self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
