"""The design-record tools on a scratch repository: index, checks, moves."""

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import archive_records
import check_docs
import gen_index
import records as rc

NEW = "2026-11-09"


def front(subject="docs", status="landed", extra=""):
    return f"---\nsubject: {subject}\nstatus: {status}\n{extra}---\n\n"


class Repo:
    def __init__(self):
        self.dir = tempfile.mkdtemp()
        self.root = Path(self.dir)

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def read(self, rel):
        return rc.read_text(self.root / rel)

    def index(self):
        gen_index.main(["--root", str(self.root)])

    def errors(self):
        return check_docs.check(self.root)

    def git_init(self):
        run = lambda *a: subprocess.run(
            ["git", *a], cwd=self.root, check=True, capture_output=True
        )
        run("init", "-q")
        run("add", "-A")

    def tracked(self):
        return rc.tracked_text_files(self.root)

    def close(self):
        shutil.rmtree(self.dir, ignore_errors=True)


class DocToolsTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.repo.write("docs/usage.md", "# Usage\n")
        self.repo.write(
            ".agents/docs/2026-09-01-old.md", "# 旧记录\n\n[gone](../../docs/gone.md)\n"
        )

    def assertClean(self):
        self.assertEqual(self.repo.errors(), [])

    def assertFails(self, needle):
        errors = self.repo.errors()
        self.assertTrue(any(needle in e for e in errors), errors)

    # ── index ──
    def test_index_lists_records_and_is_checked(self):
        self.repo.write(
            f".agents/docs/{NEW}-a-design.md", front("generator", "active") + "# A\n"
        )
        self.assertFails("README.md: stale")
        self.repo.index()
        self.assertClean()
        idx = self.repo.read(rc.INDEX)
        self.assertIn("## 进行中", idx)
        self.assertIn("### generator", idx)
        self.assertIn("- [旧记录](2026-09-01-old.md)\n", idx)
        self.assertIn(f"- [A]({NEW}-a-design.md) — active", idx)

    def test_index_check_ignores_crlf(self):
        self.repo.index()
        p = self.repo.root / rc.INDEX
        p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n"))
        self.assertTrue(gen_index.is_current(self.repo.root))

    # ── front matter ──
    def test_old_records_are_exempt(self):
        self.repo.index()
        self.assertClean()  # no front matter, broken link: both tolerated

    def test_new_record_needs_front_matter(self):
        self.repo.write(f".agents/docs/{NEW}-b.md", "# B\n")
        self.repo.index()
        self.assertFails("opens with front matter")

    def test_bad_status_and_subject(self):
        self.repo.write(f".agents/docs/{NEW}-b.md", front("Big Word", "done") + "# B\n")
        self.repo.index()
        self.assertFails("status is one of")
        self.assertFails("subject is one short")

    def test_superseded_needs_existing_successor(self):
        self.repo.write(
            f".agents/docs/{NEW}-b.md",
            front(status="superseded", extra="superseded_by: 2026-12-01-x.md\n")
            + "# B\n",
        )
        self.repo.index()
        self.assertFails("names no record")
        self.repo.write(".agents/docs/2026-12-01-x.md", front() + "# X\n")
        self.repo.index()
        self.assertClean()

    def test_new_record_links_must_resolve(self):
        self.repo.write(
            f".agents/docs/{NEW}-b.md", front() + "# B\n\n[x](../../docs/nope.md)\n"
        )
        self.repo.index()
        self.assertFails("link does not resolve: ../../docs/nope.md")

    # ── placement ──
    def test_only_docs_and_skills_under_agents(self):
        self.repo.write(".agents/plan/2026-09-02-p.md", "# P\n")
        self.repo.index()
        self.assertFails("only docs/ and skills/")

    def test_record_name_and_archive_year(self):
        self.repo.write(".agents/docs/Notes.md", "# N\n")
        self.repo.write(".agents/docs/archive/2025/2026-01-01-y.md", "# Y\n")
        self.repo.index()
        self.assertFails("Notes.md: a record is named")
        self.assertFails("lives in archive/2026/")

    def test_user_docs_do_not_cite_records(self):
        self.repo.write("README.md", "see .agents/docs/2026-09-01-old.md\n")
        self.repo.index()
        self.assertFails("README.md:1: user documentation")

    # ── moves ──
    def test_relocate_rewrites_links_both_ways(self):
        self.repo.write(
            ".agents/docs/2026-09-02-b.md",
            "# B\n\n[old](2026-09-01-old.md#s) [u](../../docs/usage.md)\n"
            "```\n[skip](2026-09-01-old.md)\n```\n",
        )
        self.repo.write("tools/x.py", "# see .agents/docs/2026-09-01-old.md\r\n")
        self.repo.git_init()
        moves = {
            ".agents/docs/2026-09-02-b.md": ".agents/docs/archive/2026/2026-09-02-b.md"
        }
        moves[".agents/docs/2026-09-01-old.md"] = (
            ".agents/docs/archive/2026/2026-09-01-old.md"
        )
        rc.relocate(self.repo.root, moves, self.repo.tracked())
        b = self.repo.read(".agents/docs/archive/2026/2026-09-02-b.md")
        self.assertIn("[old](2026-09-01-old.md#s)", b)
        self.assertIn("[u](../../../../docs/usage.md)", b)
        self.assertIn("[skip](2026-09-01-old.md)", b)  # fenced code untouched
        self.assertEqual(
            self.repo.read("tools/x.py"),
            "# see .agents/docs/archive/2026/2026-09-01-old.md\r\n",
        )

    def test_archive_moves_past_years_but_keeps_active(self):
        self.repo.write(f".agents/docs/{NEW}-c.md", front(status="active") + "# C\n")
        self.repo.write(
            ".agents/docs/2026-12-30-d.md", front() + "# D\n\n[o](2026-09-01-old.md)\n"
        )
        self.repo.index()
        self.repo.git_init()
        self.assertEqual(
            archive_records.main(
                ["--root", str(self.repo.root), "--today", "2027-01-05"]
            ),
            0,
        )
        base = self.repo.root / rc.ARCHIVE / "2026"
        self.assertEqual(
            sorted(p.name for p in base.iterdir()),
            ["2026-09-01-old.md", "2026-12-30-d.md"],
        )
        self.assertTrue((self.repo.root / rc.RECORDS / f"{NEW}-c.md").is_file())
        self.assertClean()

    def test_archive_refuses_the_current_year(self):
        with self.assertRaises(SystemExit):
            archive_records.main(
                [
                    "--root",
                    str(self.repo.root),
                    "--year",
                    "2027",
                    "--today",
                    "2027-01-05",
                ]
            )


SPEC_README = (
    "# 规范\n\n## 索引\n\n"
    "<!-- BEGIN SPEC INDEX: 由 tools/doc-tools/gen_index.py 生成，不要手工编辑 -->\n"
    "<!-- END SPEC INDEX -->\n"
)


def spec(
    number="001",
    title="示例",
    status="草案",
    version="0.1",
    date="2026-12-26",
    log=None,
    extra_meta="",
    body="## 3. 规则\n\n- **M1** 必须如此。\n- **M2** 禁止那样。\n\n",
):
    log = log if log is not None else f"| {version} | {date} | PR #1 | 首版 |\n"
    return (
        f"# BOOST-M-SPEC-{number}：{title}\n\n"
        "| 项 | 值 |\n|---|---|\n"
        f"| 规范编号 | BOOST-M-SPEC-{number} |\n"
        f"| 标题 | {title} |\n"
        f"| 状态 | {status} |\n"
        f"| 版本 | {version} |\n"
        f"| 最后修改 | {date} |\n"
        "| 对应实现 | PR #1 |\n"
        "| 执行方 | 评审 |\n"
        f"{extra_meta}\n"
        f"{body}"
        "## 9. 变更记录\n\n"
        "| 版本 | 日期 | 对应实现 | 变更 |\n|---|---|---|---|\n"
        f"{log}"
    )


class SpecsTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.close)
        self.repo.write("docs/specs/README.md", SPEC_README)
        self.repo.write(".agents/docs/2026-09-01-old.md", "# 旧记录\n")

    def assertClean(self):
        self.repo.index()
        self.assertEqual(self.repo.errors(), [])

    def assertFails(self, needle, index=True):
        if index:
            self.repo.index()
        errors = self.repo.errors()
        self.assertTrue(any(needle in e for e in errors), errors)

    def test_index_lists_specs_and_is_checked(self):
        self.repo.write("docs/specs/a-topic.md", spec())
        self.assertFails("docs/specs/README.md: stale", index=False)
        self.assertEqual(gen_index.main(["--root", str(self.repo.root), "--check"]), 1)
        self.assertClean()
        text = self.repo.read("docs/specs/README.md")
        self.assertIn("| [BOOST-M-SPEC-001](a-topic.md) | 示例 | 草案 | 0.1 |", text)
        self.assertTrue(text.startswith("# 规范\n"))
        self.assertEqual(gen_index.main(["--root", str(self.repo.root), "--check"]), 0)

    def test_index_keeps_crlf(self):
        self.repo.write("docs/specs/README.md", SPEC_README.replace("\n", "\r\n"))
        self.repo.write("docs/specs/a-topic.md", spec())
        self.assertClean()
        self.assertNotIn(
            "\n", self.repo.read("docs/specs/README.md").replace("\r\n", "")
        )

    def test_index_needs_markers(self):
        self.repo.write("docs/specs/README.md", "# 规范\n")
        self.assertFails("holds the generated region markers")

    def test_title_and_metadata(self):
        self.repo.write(
            "docs/specs/a-topic.md",
            spec().replace("# BOOST-M-SPEC-001：", "# SPEC-001: "),
        )
        self.assertFails("the title is '# BOOST-M-SPEC-NNN：<标题>'")
        self.repo.write(
            "docs/specs/a-topic.md", spec().replace("| 执行方 | 评审 |\n", "")
        )
        self.assertFails("metadata lacks '执行方'")
        self.repo.write("docs/specs/a-topic.md", spec(extra_meta="| 作者 | x |\n"))
        self.assertFails("unknown metadata key '作者'")
        self.repo.write("docs/specs/a-topic.md", spec(status="完成"))
        self.assertFails("状态 is")
        self.repo.write(
            "docs/specs/a-topic.md",
            spec(version="1", log="| 1 | 2026-12-26 | x | y |\n"),
        )
        self.assertFails("版本 is <major>.<minor>")

    def test_title_matches_metadata(self):
        self.repo.write(
            "docs/specs/a-topic.md",
            spec().replace("| 标题 | 示例 |", "| 标题 | 别的 |"),
        )
        self.assertFails("the title differs from 标题")

    def test_numbers_are_unique(self):
        self.repo.write("docs/specs/a-topic.md", spec())
        self.repo.write("docs/specs/b-topic.md", spec(title="另一个"))
        self.assertFails("BOOST-M-SPEC-001 is also declared by b-topic.md")

    def test_superseded_names_an_existing_spec(self):
        self.repo.write(
            "docs/specs/a-topic.md", spec(status="已废弃（被 BOOST-M-SPEC-002 取代）")
        )
        self.assertFails("状态 names no specification: BOOST-M-SPEC-002")
        self.repo.write("docs/specs/b-topic.md", spec(number="002", title="新"))
        self.assertClean()

    def test_change_log_matches_version(self):
        self.repo.write(
            "docs/specs/a-topic.md",
            spec(version="0.2", log="| 0.1 | 2026-12-26 | PR #1 | 首版 |\n"),
        )
        self.assertFails("the newest change log row is 0.1, 版本 is 0.2")
        self.repo.write(
            "docs/specs/a-topic.md", spec(log="| 0.1 | 2026-12-01 | PR #1 | 首版 |\n")
        )
        self.assertFails("dated 2026-12-01")
        self.repo.write("docs/specs/a-topic.md", spec() + "\n## 附录\n")
        self.assertFails("the last '## ' section is the change log")

    def test_rule_identifiers_are_unique(self):
        body = "## 3. 规则\n\n- **M1** 一。\n- **M1** 二。\n\n```text\n- **M2** a\n- **M2** b\n```\n\n"
        self.repo.write("docs/specs/a-topic.md", spec(body=body))
        errors = (self.repo.index(), self.repo.errors())[1]
        self.assertEqual(sum("rule M1 repeats" in e for e in errors), 1, errors)
        self.assertFalse(any("M2" in e for e in errors), errors)

    def test_layout(self):
        self.repo.write("docs/specs/A_Topic.md", spec())
        self.assertFails("a specification is named <topic>.md")
        self.repo.write("docs/specs/notes.txt", "x\n")
        self.assertFails("only markdown belongs under docs/specs/")

    def test_records_only_in_metadata_row(self):
        row = "| 相关设计记录 | `.agents/docs/2026-09-01-old.md` |\n"
        self.repo.write("docs/specs/a-topic.md", spec(extra_meta=row))
        self.assertClean()
        self.repo.write(
            "docs/specs/a-topic.md",
            spec(
                extra_meta=row,
                body="## 3. 规则\n\n见 .agents/docs/2026-09-01-old.md\n\n",
            ),
        )
        self.assertFails("user documentation does not cite design records")
        self.repo.write(
            "docs/specs/a-topic.md",
            spec(extra_meta="| 相关设计记录 | `.agents/docs/2026-09-02-gone.md` |\n"),
        )
        self.assertFails(
            "相关设计记录 names no record: .agents/docs/2026-09-02-gone.md"
        )
        self.repo.write("docs/specs/README.md", SPEC_README + "\n" + row)
        self.repo.write("docs/specs/a-topic.md", spec())
        self.repo.index()
        errors = self.repo.errors()
        self.assertTrue(
            any(
                e.startswith("docs/specs/README.md:") and "user documentation" in e
                for e in errors
            ),
            errors,
        )


if __name__ == "__main__":
    unittest.main()
