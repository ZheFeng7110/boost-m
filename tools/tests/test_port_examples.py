"""Regression tests for porting upstream examples to doctest."""

import os
import sys
import tempfile
import unittest
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

# The oracle setup clears CLANG_NO_DEFAULT_CONFIG at import time.
with patch.dict(os.environ):
    from port_tests import port_examples as pe
    from port_tests.libs import beast
    from port_tests.libs import test as boost_test


class CHeaderTests(unittest.TestCase):
    def test_global_names_restore_stripped_headers(self):
        kept, body = pe.strip_includes(
            "#include <cstdint>\n::uint16_t v = 0; auto x = ::sin(0.0);", None
        )
        self.assertEqual(
            pe.c_headers_used(body, kept), ["#include <cmath>", "#include <cstdint>"]
        )

    def test_global_and_unqualified_names_respect_kept_headers(self):
        for prefix in ("", "::"):
            with self.subTest(prefix=prefix):
                body = f"{prefix}signal(2, handler); {prefix}int32_t i; {prefix}cos(i);"
                self.assertEqual(
                    pe.c_headers_used(body, ["#include <cmath>"]),
                    ["#include <csignal>", "#include <cstdint>"],
                )

    def test_namespace_and_member_names_do_not_add_headers(self):
        body = (
            "std::uint16_t i; boost::int32_t j; ::std::sin(i); "
            "ns::cos(j); std::signal(2, handler); obj.sin(i); ptr->signal();"
        )
        self.assertEqual(pe.c_headers_used(body, []), [])


class GeneratedHelperTests(unittest.TestCase):
    def test_loopback_helpers_match_the_committed_tests(self):
        # No Boost archive or compiler needed to check the embedded helpers.
        tests = pe.ROOT / "tests"
        helpers = pe.common.HELPERS
        copies = {
            "asio.hpp": [
                *tests.glob("asio/examples_cpp*.cpp"),
                *tests.glob("asio/network_*.cpp"),
                *tests.glob("beast/examples_*.cpp"),
                tests / "cobalt/examples.cpp",
                tests / "mqtt5/examples.cpp",
            ],
            "mqtt5.hpp": [tests / "mqtt5/examples.cpp", tests / "mqtt5/broker.hpp"],
        }
        for name, paths in copies.items():
            helper = (helpers / name).read_bytes()
            for path in paths:
                with self.subTest(helper=name, path=path.relative_to(tests)):
                    self.assertEqual(path.read_bytes().count(helper), 1)


class PlatformOutputTests(unittest.TestCase):
    def test_describe_pair_follows_the_example_guard(self):
        common = "&ex_pm_to_string::X::m [int]\n"
        pair = "&ex_pm_to_string::pair<int, float>::second [float]\n"
        check = pe.output_check("describe", "pm_to_string", common + pair)
        normal, msvc = check.split("#else\n")
        self.assertIn("#if !defined(_MSC_VER) || defined(__clang__)", normal)
        self.assertIn(pe.raw(common + pair), normal)
        self.assertIn(pe.raw(common), msvc)
        self.assertNotIn(pair, msvc)
        self.assertIn("#endif\n    CHECK(ex_out.str() == expected);", msvc)
        # A new last line must not be silently dropped on MSVC.
        with self.assertRaisesRegex(ValueError, "pm_to_string"):
            pe.output_check("describe", "pm_to_string", common + pair + "more\n")

    def test_boost_test_mpl_spelling_is_specific_to_template_example(self):
        template = boost_test.harness_for("test_case_template_example")
        self.assertIn("boost__mpl__integral_c", template)
        self.assertIn('std::regex_replace(s, mpl_ns, "mpl___integral_c")', template)
        other = boost_test.harness_for("const_string_test")
        self.assertNotIn("mpl_ns", other)
        self.assertNotIn("MPL_NORMALIZATION", template + other)


class ClientOrderTests(unittest.TestCase):
    def test_advanced_server_runs_http_before_websocket(self):
        # Use the actual recipe with a minimal server, without the Boost archive.
        with patch.object(beast.Gen, "run", lambda gen: gen.opts):
            opts = beast.websocket()
        key = "advanced/server/advanced_server"
        clients = [
            value
            for flag, value in pairwise(opts)
            if flag == "--serve" and value.startswith(key + "=")
        ]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "example" / (key + ".cpp")
            src.parent.mkdir(parents=True)
            src.write_text("int main() { return 0; }\n")
            out = Path(tmp) / "out.cpp"
            args = [
                "port_examples.py",
                "--lib=beast",
                "--modules=beast",
                f"--out={out}",
            ]
            for client in clients:
                args.extend(["--serve", client])
            with (
                patch.object(sys, "argv", [*args, str(src)]),
                patch.object(pe, "oracle", return_value=((0, ""), None)) as oracle,
                patch.dict(pe.ORACLE_PARTS),
            ):
                pe.main()
            for text in (oracle.call_args.kwargs["text"], out.read_text()):
                self.assertEqual(text.count("ex_serve_async("), 1)
                self.assertIn(
                    'int rc = ex_http_get(ex_port, "/index.html");\n'
                    '    rc += ex_ws_exchange(ex_port, "hello beast");',
                    text,
                )
