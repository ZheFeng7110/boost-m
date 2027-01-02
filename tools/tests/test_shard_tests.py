import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

TOOLS_DIR = Path(__file__).resolve().parents[1]
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from ci import shard_tests as st


class ShardTestsUnit(unittest.TestCase):
    def test_substring_components_chains_and_diamonds(self):
        names = [
            "foo",
            "foobar",
            "foobarbaz",
            "io",
            "geometry/examples",
            "geometry/examples_strategies_io",
            "zeta",
            "omega",
        ]
        comps = st.substring_components(names)
        self.assertEqual(
            comps,
            [
                ["foo", "foobar", "foobarbaz"],
                ["geometry/examples", "geometry/examples_strategies_io", "io"],
                ["omega"],
                ["zeta"],
            ],
        )

    def test_partition_shards_deterministic_and_biased(self):
        names = [f"lib_{i:02d}" for i in range(40)] + [
            f"test/included/ex_{i:02d}" for i in range(20)
        ]
        s1 = st.partition_shards(names, 2, shard1_bias=30.0)
        s2 = st.partition_shards(names, 2, shard1_bias=30.0)
        self.assertEqual(s1, s2)
        self.assertEqual(set(s1[0]) & set(s2[1]), set())
        self.assertEqual(set(s1[0]) | set(s1[1]), set(names))
        # Shard 1 has a +30.0 bias, so it receives strictly less test weight than shard 2.
        w0 = sum(st.test_weight(n) for n in s1[0])
        w1 = sum(st.test_weight(n) for n in s1[1])
        self.assertLess(w0, w1)

    def test_partition_shards_single_and_three(self):
        names = ["alpha", "beta", "gamma", "delta", "epsilon"]
        one = st.partition_shards(names, 1)
        self.assertEqual(one, [sorted(names)])

        three = st.partition_shards(names, 3, shard1_bias=0.0)
        self.assertEqual(len(three), 3)
        self.assertEqual(set().union(*three), set(names))
        self.assertEqual(sum(len(s) for s in three), len(names))

    def test_minimal_filters_and_verify_partition(self):
        names = ["io", "asio/api", "geometry/examples_io", "alpha", "alphabet"]
        shards = st.partition_shards(names, 2, shard1_bias=0.0)
        filters = [st.minimal_filters(s) for s in shards]
        # Each component reduces to its shortest root.
        self.assertEqual(sorted(f for grp in filters for f in grp), ["alpha", "io"])
        verified = st.verify_partition(names, filters)
        self.assertEqual(verified, shards)

    def test_verify_partition_rejects_overlap_and_missing(self):
        with self.assertRaisesRegex(ValueError, "both shard"):
            st.verify_partition(["io", "asio"], [["io"], ["asio"]])
        with self.assertRaisesRegex(ValueError, "missing"):
            st.verify_partition(["alpha", "beta"], [["alpha"], ["gamma"]])
        with self.assertRaisesRegex(ValueError, "empty filters"):
            st.verify_partition(["alpha", "beta"], [["alpha"], []])

    def test_parse_shard_spec(self):
        self.assertEqual(st.parse_shard_spec("1/2"), (1, 2))
        self.assertEqual(st.parse_shard_spec("3/3"), (3, 3))
        for bad in ("0/2", "3/2", "1", "a/b", "1/2/3"):
            with self.assertRaises(ValueError):
                st.parse_shard_spec(bad)

    def test_build_test_command_with_passthrough(self):
        cmd = st.build_test_command(
            "/bin/mcpp",
            ["alpha", "beta"],
            toolchain="gcc@16.1.0",
            features="asio,beast",
            message_format="json",
            strict=True,
            passthrough=["--list_content", "--", "--list-test-cases"],
        )
        self.assertEqual(
            cmd,
            [
                "/bin/mcpp",
                "test",
                "--strict",
                "--toolchain",
                "gcc@16.1.0",
                "--features",
                "asio,beast",
                "--message-format",
                "json",
                "alpha",
                "beta",
                "--",
                "--list_content",
                "--",
                "--list-test-cases",
            ],
        )

    def test_cmd_run_with_filters_json_and_strict(self):
        args = st.parse_args(
            [
                "run",
                "--filters-json",
                '["json/", "url/"]',
                "--strict",
                "--toolchain",
                "llvm@23.1.3",
                "--features",
                "asio",
            ]
        )
        with (
            mock.patch.object(st.subprocess, "run") as run_mock,
            mock.patch.object(sys, "stderr", new_callable=io.StringIO),
        ):
            run_mock.return_value = mock.Mock(returncode=0)
            rc = st.cmd_run(args)
        self.assertEqual(rc, 0)
        run_mock.assert_called_once_with(
            [
                "mcpp",
                "test",
                "--strict",
                "--toolchain",
                "llvm@23.1.3",
                "--features",
                "asio",
                "json/",
                "url/",
            ],
            cwd=st.ROOT,
            check=False,
        )

    def test_cmd_run_writes_output_and_handles_allow_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "nested" / "listing.ndjson"
            args = st.parse_args(
                [
                    "run",
                    "--shard",
                    "1/2",
                    "--toolchain",
                    "gcc@16.1.0",
                    "--features",
                    "asio",
                    "--message-format",
                    "json",
                    "--output",
                    str(out_path),
                    "--allow-nonzero",
                    "--",
                    "--list_content",
                    "--",
                    "--list-test-cases",
                ]
            )
            sample_tests = [f"pkg_{i:02d}" for i in range(80)]
            with (
                mock.patch.object(st, "discover_tests", return_value=sample_tests),
                mock.patch.object(st.subprocess, "run") as run_mock,
                mock.patch.object(sys, "stderr", new_callable=io.StringIO),
            ):

                def fake_run(cmd, cwd, stdout=None, check=False):
                    self.assertIn("--", cmd)
                    sep = cmd.index("--")
                    self.assertEqual(
                        cmd[sep + 1 :], ["--list_content", "--", "--list-test-cases"]
                    )
                    self.assertIsNotNone(stdout)
                    stdout.write(b'{"test":"alpha"}\n')
                    return mock.Mock(returncode=1)

                run_mock.side_effect = fake_run
                rc = st.cmd_run(args)
            self.assertEqual(rc, 0)
            self.assertEqual(out_path.read_text(encoding="utf-8"), '{"test":"alpha"}\n')


if __name__ == "__main__":
    unittest.main()
