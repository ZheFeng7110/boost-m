import json
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ci import select_ci as sc


class SelectCITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.group_a, cls.group_b = sc.load_feature_groups()
        cls.root_tests = sc.existing_root_tests()

    def classify(self, paths, *, root_tests=None):
        return sc.classify_changes(
            paths,
            group_a=self.group_a,
            group_b=self.group_b,
            root_tests=self.root_tests if root_tests is None else root_tests,
        )

    def test_docs_and_non_build_only_skips_compile_and_ast(self):
        sel = self.classify(
            [
                "docs/usage.md",
                "README.md",
                "README.zh.md",
                ".agents/docs/2026-11-09-module-test-hardening-design.md",
                "tools/doc-tools/check_docs.py",
                ".github/pull_request_template.md",
                ".github/workflows/check-docs.yml",
                "tombi.toml",
            ]
        )
        self.assertEqual(sel["mode"], "skip")
        self.assertFalse(sel["run_tests"])
        self.assertEqual(sel["test_groups"], [])
        self.assertFalse(sel["run_build"])
        self.assertFalse(sel["run_examples"])
        self.assertFalse(sel["run_coverage_verify"])
        self.assertFalse(sel["run_verify_scripts"])

    def test_single_lib_group_a_root_tests(self):
        sel = self.classify(["tests/json/examples.cpp", "tests/json/coverage.toml"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertTrue(sel["run_tests"])
        self.assertEqual(sel["test_groups"], ["A"])
        self.assertFalse(sel["run_build"])
        self.assertEqual(sel["subprojects"], [])
        self.assertEqual(sel["root_test_mode"], "filter")
        self.assertEqual(sel["root_test_filters"], ["json/"])
        self.assertFalse(sel["run_examples"])
        self.assertFalse(sel["run_coverage_verify"])
        self.assertFalse(sel["run_verify_scripts"])

    def test_single_lib_group_b_root_tests(self):
        sel = self.classify(["tests/asio/examples_cpp20.cpp"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertTrue(sel["run_tests"])
        self.assertEqual(sel["test_groups"], ["B"])
        self.assertFalse(sel["run_build"])
        self.assertEqual(sel["root_test_mode"], "filter")
        self.assertEqual(sel["root_test_filters"], ["asio/"])
        self.assertFalse(sel["run_examples"])
        self.assertFalse(sel["run_verify_scripts"])

    def test_single_top_level_test_cpp(self):
        sel = self.classify(["tests/program_options_invalid_value.cpp"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertEqual(sel["test_groups"], ["A"])
        self.assertEqual(sel["root_test_filters"], ["program_options_invalid_value"])

    def test_subproject_dll_only_runs_group_a_with_build(self):
        sel = self.classify(["tests/dll/tutorial1.cpp"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertTrue(sel["run_tests"])
        self.assertEqual(sel["test_groups"], ["A"])
        self.assertTrue(sel["run_build"])
        self.assertEqual(sel["subprojects"], ["boost-m-tests-dll"])
        self.assertEqual(sel["root_test_mode"], "none")
        self.assertEqual(sel["root_test_filters"], [])
        self.assertFalse(sel["run_examples"])
        self.assertFalse(sel["run_verify_scripts"])

    def test_subproject_utf_only(self):
        sel = self.classify(["tests/test/utf/utf_example.cpp"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertEqual(sel["test_groups"], ["A"])
        self.assertTrue(sel["run_build"])
        self.assertEqual(sel["subprojects"], ["boost-m-tests-test-utf"])
        self.assertEqual(sel["root_test_mode"], "none")

    def test_boost_test_included_only(self):
        sel = self.classify(["tests/test/included/ex01.cpp"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertEqual(sel["test_groups"], ["B"])
        self.assertFalse(sel["run_build"])
        self.assertEqual(sel["subprojects"], [])
        self.assertEqual(sel["root_test_mode"], "filter")
        self.assertEqual(sel["root_test_filters"], ["test/included/"])

    def test_boost_test_custom_types_only(self):
        sel = self.classify(["tests/test/custom_types.cpp"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertEqual(sel["test_groups"], ["B"])
        self.assertFalse(sel["run_build"])
        self.assertEqual(sel["subprojects"], [])
        self.assertEqual(sel["root_test_mode"], "filter")
        self.assertEqual(sel["root_test_filters"], ["test/custom_types"])

    def test_boost_test_shared_coverage_runs_utf_and_all_root_test_dir(self):
        sel = self.classify(["tests/test/coverage.toml"])
        self.assertEqual(sel["mode"], "targeted")
        self.assertEqual(sel["test_groups"], ["A"])
        self.assertTrue(sel["run_build"])
        self.assertEqual(sel["subprojects"], ["boost-m-tests-test-utf"])
        self.assertEqual(sel["root_test_mode"], "filter")
        self.assertEqual(sel["root_test_filters"], ["test/"])
        # Verify "test/" covers both test/custom_types and test/included/*
        self.assertIn("test/custom_types", self.root_tests)
        self.assertTrue(any(t.startswith("test/included/") for t in self.root_tests))

    def test_deleted_or_non_test_paths_do_not_emit_dead_filters(self):
        # Deleted top-level test file and non-test file under unsupported lib
        sel = self.classify(["tests/deleted_nonexistent_test.cpp"])
        self.assertEqual(sel["mode"], "skip")
        self.assertFalse(sel["run_tests"])
        self.assertEqual(sel["root_test_filters"], [])

        sel2 = self.classify(["tests/context/README.md", "tests/coroutine2/notes.txt"])
        self.assertEqual(sel2["mode"], "skip")
        self.assertFalse(sel2["run_tests"])
        self.assertEqual(sel2["root_test_filters"], [])

        # Mixed deleted + live test keeps only the live filter
        sel3 = self.classify(
            ["tests/deleted_nonexistent_test.cpp", "tests/json/examples.cpp"]
        )
        self.assertEqual(sel3["mode"], "targeted")
        self.assertEqual(sel3["root_test_filters"], ["json/"])

    def test_shared_test_header_triggers_full_tests_not_ast(self):
        sel = self.classify(["tests/test_assert.hpp"])
        self.assertEqual(sel["mode"], "full")
        self.assertEqual(sel["test_groups"], ["A", "B"])
        self.assertTrue(sel["run_coverage_verify"])
        self.assertFalse(sel["run_verify_scripts"])

    def test_examples_only_skips_test_matrix_and_ast(self):
        sel = self.classify(
            ["examples/basic/src/main.cpp", "templates/basic/src/main.cpp"]
        )
        self.assertEqual(sel["mode"], "targeted")
        self.assertFalse(sel["run_tests"])
        self.assertTrue(sel["run_examples"])
        self.assertFalse(sel["run_verify_scripts"])

    def test_generator_script_only_runs_verify_scripts_only(self):
        sel = self.classify(
            ["tools/gen_exports.py", ".github/workflows/verify-scripts.yml"]
        )
        self.assertEqual(sel["mode"], "skip")
        self.assertFalse(sel["run_tests"])
        self.assertFalse(sel["run_examples"])
        self.assertTrue(sel["run_verify_scripts"])

    def test_core_changes_run_everything(self):
        for core_path in (
            "src/json.cppm",
            "port/thread_extras.cpp",
            "upstream/boost/boost/version.hpp",
            "patches/io.patch",
            "mcpp.toml",
            "xlings.toml",
            "tools/ci/select_ci.py",
        ):
            sel = self.classify([core_path])
            self.assertEqual(sel["mode"], "full", core_path)
            self.assertEqual(sel["test_groups"], ["A", "B"], core_path)
            self.assertTrue(sel["run_build"], core_path)
            self.assertTrue(sel["run_examples"], core_path)
            self.assertTrue(sel["run_coverage_verify"], core_path)
            self.assertTrue(sel["run_verify_scripts"], core_path)

    def test_unknown_path_and_missing_base_fail_closed(self):
        for arg in (None, ["some_new_top_level_file.txt"]):
            sel = self.classify(arg)
            self.assertEqual(sel["mode"], "full")
            self.assertEqual(sel["test_groups"], ["A", "B"])
            self.assertTrue(sel["run_verify_scripts"])

    def test_workflow_dispatch_and_github_output(self):
        full = sc.select_from_scope("all", group_a=self.group_a, group_b=self.group_b)
        self.assertEqual(full["mode"], "full")
        self.assertTrue(full["run_verify_scripts"])

        targeted = sc.select_from_scope(
            "json/ dll", group_a=self.group_a, group_b=self.group_b
        )
        self.assertEqual(targeted["mode"], "targeted")
        self.assertEqual(targeted["test_groups"], ["A"])
        self.assertEqual(targeted["subprojects"], ["boost-m-tests-dll"])
        self.assertEqual(targeted["root_test_filters"], ["json/"])

        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "github_output"
            sc.write_github_output(targeted, out)
            kv = dict(
                line.split("=", 1)
                for line in out.read_text(encoding="utf-8").splitlines()
            )
            self.assertEqual(kv["mode"], "targeted")
            self.assertEqual(kv["run_tests"], "true")
            self.assertEqual(json.loads(kv["test_groups"]), ["A"])
            self.assertEqual(json.loads(kv["root_test_filters"]), ["json/"])
            self.assertEqual(kv["run_verify_scripts"], "false")


if __name__ == "__main__":
    unittest.main()
