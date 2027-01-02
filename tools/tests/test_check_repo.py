import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ci import check_repo as cr


def _write_min_repo(
    root: Path,
    *,
    xlings_mcpp: str = "2026.12.18.1",
    wf_mcpp: str = "2026.12.18.1",
    pkg_mcpp: str = ">=2026.12.18.1",
    in_mcpp: str | None = None,
    group_a: str = "optional,variant",
    group_b: str = "asio,version",
    extra_features: str = "",
) -> Path:
    (root / "xlings.toml").write_text(
        f'[dependencies]\nmcpp = "{xlings_mcpp}"\n', encoding="utf-8"
    )
    wf_dir = root / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    (wf_dir / "tests.yml").write_text(
        "name: Build and Tests\n\n"
        "env:\n"
        f'  MCPP_VERSION: "{wf_mcpp}"\n'
        f'  BOOST_GROUP_A: "{group_a}"\n'
        f'  BOOST_GROUP_B: "{group_b}"\n\n'
        "jobs:\n"
        "  test:\n"
        "    runs-on: ubuntu-latest\n",
        encoding="utf-8",
    )
    manifest = (
        "[package]\n"
        'name = "boost"\n'
        f'mcpp = "{pkg_mcpp}"\n\n'
        "[features]\n"
        "all-modules = {}\n"
        "optional = {}\n"
        "variant = {}\n"
        "asio = {}\n"
        "version = {}\n"
        "backend-asio-none = {}\n"
        f"{extra_features}"
    )
    (root / "mcpp.toml").write_text(manifest, encoding="utf-8")
    (root / "mcpp").mkdir(exist_ok=True)
    (root / "mcpp" / "mcpp.toml.in").write_text(
        f'[package]\nname = "boost"\nmcpp = "{in_mcpp or pkg_mcpp}"\n',
        encoding="utf-8",
    )
    return root


class CheckRepoTests(unittest.TestCase):
    def test_real_repo_passes_all_checks(self):
        results = cr.run_checks()
        self.assertEqual(set(results.keys()), set(cr.ALL_CHECKS))
        for name, errs in results.items():
            self.assertEqual(errs, [], f"{name} failed: {errs}")

    def test_parse_workflow_env(self):
        with tempfile.TemporaryDirectory() as td:
            root = _write_min_repo(Path(td))
            env = cr.parse_workflow_env(root / ".github/workflows/tests.yml")
            self.assertEqual(env["MCPP_VERSION"], "2026.12.18.1")
            self.assertEqual(env["BOOST_GROUP_A"], "optional,variant")
            self.assertEqual(env["BOOST_GROUP_B"], "asio,version")

    def test_mcpp_version_alignment_ok_and_failures(self):
        with tempfile.TemporaryDirectory() as td:
            root = _write_min_repo(Path(td))
            self.assertEqual(cr.check_mcpp_version_alignment(root), [])

        with tempfile.TemporaryDirectory() as td:
            root = _write_min_repo(
                Path(td), xlings_mcpp="2026.12.18.1", wf_mcpp="2026.12.24.1"
            )
            errs = cr.check_mcpp_version_alignment(root)
            self.assertTrue(any("mismatch" in e for e in errs), errs)

        with tempfile.TemporaryDirectory() as td:
            root = _write_min_repo(
                Path(td), xlings_mcpp="2026.12.18.1", pkg_mcpp=">=2026.12.22.1"
            )
            errs = cr.check_mcpp_version_alignment(root)
            self.assertTrue(any("newer than xlings.toml pin" in e for e in errs), errs)

        with tempfile.TemporaryDirectory() as td:
            root = _write_min_repo(
                Path(td), pkg_mcpp=">=2026.12.18.1", in_mcpp=">=2026.12.10.1"
            )
            errs = cr.check_mcpp_version_alignment(root)
            self.assertTrue(any("disagree" in e for e in errs), errs)

    def test_feature_groups_ok_overlap_missing_unknown_duplicate_nonlib(self):
        with tempfile.TemporaryDirectory() as td:
            root = _write_min_repo(Path(td))
            self.assertEqual(cr.check_feature_groups(root), [])

            # Overlap
            errs = cr.check_feature_groups(
                root, group_a="optional,variant,asio", group_b="asio,version"
            )
            self.assertTrue(any("overlap" in e for e in errs), errs)

            # Missing feature
            errs = cr.check_feature_groups(
                root, group_a="optional", group_b="asio,version"
            )
            self.assertTrue(
                any("miss library" in e and "variant" in e for e in errs), errs
            )

            # Unknown feature
            errs = cr.check_feature_groups(
                root, group_a="optional,variant,ghost", group_b="asio,version"
            )
            self.assertTrue(any("unknown" in e and "ghost" in e for e in errs), errs)

            # Duplicate inside group
            errs = cr.check_feature_groups(
                root, group_a="optional,optional,variant", group_b="asio,version"
            )
            self.assertTrue(any("duplicates" in e for e in errs), errs)

            # Backend profile or aggregate placed into a group
            errs = cr.check_feature_groups(
                root,
                group_a="optional,variant,all-modules",
                group_b="asio,version,backend-asio-none",
            )
            self.assertTrue(
                any("aggregates or backend profiles" in e for e in errs), errs
            )

    def test_cli_only_and_skip(self):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            rc = cr.main(["--only", "mcpp_version", "--only", "feature_groups"])
        self.assertEqual(rc, 0)
        text = out.getvalue()
        self.assertIn("[ok]   mcpp_version", text)
        self.assertIn("[ok]   feature_groups", text)
        self.assertNotIn("docs", text)


if __name__ == "__main__":
    unittest.main()
