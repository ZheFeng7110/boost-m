"""C headers required by examples after switching to import std."""

import os
import unittest
from unittest.mock import patch

# The oracle setup clears CLANG_NO_DEFAULT_CONFIG at import time.
with patch.dict(os.environ):
    from port_tests import port_examples as pe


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
