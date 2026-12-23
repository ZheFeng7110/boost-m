"""Policy `unreachable`: the names importers can no longer spell, listed in
skipped.txt for tools/ci/check_reachable.py."""

import tempfile
import unittest
from pathlib import Path
from typing import ClassVar

import gen_exports

RULE = {
    "reason": "MPL is\ninclude-only.",
    "names": {"boost::mpl::lambda": ["heap", "units"], "boost::mpl::always": ["heap"]},
}


def run(*rules):
    return gen_exports.unreachable_entries(
        gen_exports.Policy({"unreachable": list(rules)}), ["heap", "units"]
    )


class UnreachableTests(unittest.TestCase):
    def test_one_entry_per_module_and_name(self):
        entries, errors = run(RULE)
        self.assertEqual(errors, [])
        self.assertEqual(
            [e[:4] for e in entries],
            [
                ("heap", "unreachable", "boost::mpl::always", ""),
                ("heap", "unreachable", "boost::mpl::lambda", ""),
                ("units", "unreachable", "boost::mpl::lambda", ""),
            ],
        )

    def test_no_rules(self):
        self.assertEqual(
            gen_exports.unreachable_entries(gen_exports.Policy({}), ["heap"]), ([], [])
        )

    def test_errors(self):
        for rule, message in (
            ({"names": {"boost::a": ["heap"]}}, "no reason"),
            ({"reason": " ", "names": {"boost::a": ["heap"]}}, "no reason"),
            (
                {"reason": "r", "names": {"boost::a": ["heep"]}},
                "unknown library 'heep'",
            ),
            (
                {"reason": "r", "names": {"boost::mpl::lambda": ["units"]}},
                "'units' is listed twice",
            ),
        ):
            errors = run(RULE, rule)[1]
            self.assertEqual(len(errors), 1, errors)
            self.assertIn(message, errors[0])


class SkippedFileTests(unittest.TestCase):
    ENTRIES: ClassVar = [
        ("core", "drop", "boost::size", "", "ambiguous"),
        ("heap", "unreachable", "boost::mpl::lambda", "", "MPL"),
        ("json", "guard", "boost::json::x", "defined(A)", "reason"),
        (
            "numeric",
            "skip-directive",
            "boost::ublas::detail",
            "boost::other, boost::ublas",
            "helpers",
        ),
    ]

    def test_entries_round_trip(self):
        # A --libs run keeps the other libraries' entries from the file.
        with tempfile.TemporaryDirectory() as tmp:
            gen_exports.write_meta(Path(tmp), {}, self.ENTRIES)
            path = Path(tmp) / "generated" / "meta" / "skipped.txt"
            text = path.read_text(encoding="utf-8")
            self.assertEqual(gen_exports._read_skipped(path), self.ENTRIES)
        self.assertIn("json guard boost::json::x if defined(A) -- reason\n", text)
        self.assertIn(
            "numeric skip-directive boost::ublas::detail using "
            "boost::other, boost::ublas -- helpers\n",
            text,
        )


if __name__ == "__main__":
    unittest.main()
