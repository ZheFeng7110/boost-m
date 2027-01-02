import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ci import check_symbols as cs


class CheckSymbolsTests(unittest.TestCase):
    def test_tu_key_extraction_and_filtering(self):
        base = Path("/repo/target")
        self.assertEqual(
            cs.tu_key_of(
                base
                / "x86_64-linux-gnu/fp1/obj/mcpplibs_mwrap_boost/h1/port/thread_extras.o",
                base,
            ),
            "port/thread_extras.o",
        )
        self.assertEqual(
            cs.tu_key_of(
                base
                / "x86_64-linux-gnu/fp1/obj/mcpplibs_mwrap_boost/h1/upstream/boost/libs/thread/src/future.o",
                base,
            ),
            "upstream/boost/libs/thread/src/future.o",
        )
        # Host build.mcpp objects and unrelated packages must be skipped.
        self.assertIsNone(
            cs.tu_key_of(
                base
                / ".build-mcpp/host/abc/target/x86_64-linux-gnu/fp/obj/mcpp_core/h/mcpp.m.o",
                base,
            )
        )
        self.assertIsNone(
            cs.tu_key_of(
                base / "x86_64-linux-gnu/fp1/obj/compat_doctest/h1/doctest.o",
                base,
            )
        )

    def test_parse_nm_output_filters_only_strong_globals(self):
        sample = """\
/a/foo.o:0000000000000000 T strong_func
/a/foo.o:0000000000000010 D strong_data
/a/foo.o:0000000000000020 B strong_bss
/a/foo.o:0000000000000030 R strong_rodata
/a/foo.o:0000000000000040 W weak_inline
/a/foo.o:0000000000000050 V weak_vtable
/a/foo.o:0000000000000060 u unique_global
/a/foo.o:0000000000000070 t local_static
/b/bar.o:0000000000000000 C strong_common
"""
        parsed = cs.parse_nm_output(sample)
        self.assertEqual(
            parsed[Path("/a/foo.o")],
            {"strong_func", "strong_data", "strong_bss", "strong_rodata"},
        )
        self.assertEqual(parsed[Path("/b/bar.o")], {"strong_common"})

    def test_clashes_detects_duplicates_and_ignores_unique(self):
        defs = {
            "port/thread_extras.o": {"sym_a", "sym_shared"},
            "upstream/boost/libs/thread/src/pthread/thread.o": {"sym_b", "sym_shared"},
            "upstream/boost/libs/system/src/error_code.o": {"sym_c"},
        }
        found = cs.clashes(defs)
        self.assertEqual(
            found,
            {
                (
                    "port/thread_extras.o",
                    "upstream/boost/libs/thread/src/pthread/thread.o",
                ): ["sym_shared"]
            },
        )
        self.assertEqual(cs.clashes({"a.o": {"x"}, "b.o": {"y"}}), {})

    def test_same_tu_across_two_fingerprints_does_not_self_collide(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p1 = (
                root
                / "x86_64-linux-gnu/fpA/obj/mcpplibs_mwrap_boost/h1/port/system_extras.o"
            )
            p2 = (
                root
                / "x86_64-linux-gnu/fpB/obj/mcpplibs_mwrap_boost/h2/port/system_extras.o"
            )
            p3 = (
                root
                / "x86_64-linux-gnu/fpA/obj/mcpplibs_mwrap_boost/h1/port/thread_extras.o"
            )
            for p in (p1, p2, p3):
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"")

            fake_nm = (
                f"{p1}:0000000000000000 T boost_system_sym\n"
                f"{p2}:0000000000000000 T boost_system_sym\n"
                f"{p3}:0000000000000000 T boost_thread_sym\n"
            )
            with mock.patch.object(
                cs.subprocess,
                "run",
                return_value=mock.Mock(stdout=fake_nm, returncode=0),
            ):
                defs = cs.definitions_under([root])
            self.assertEqual(cs.clashes(defs), {})
            self.assertEqual(
                set(defs.keys()), {"port/system_extras.o", "port/thread_extras.o"}
            )

    def test_main_returns_2_when_no_objects_found(self):
        with tempfile.TemporaryDirectory() as td:
            rc = cs.main([td])
            self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
