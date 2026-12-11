# -*- coding: utf-8 -*-
"""게시 스크립트(scripts/journal/publish.py) 시험. 임시 폴더에 가짜 저장소를 만들어 돌린다.

돌리는 법(저장소 폴더에서):
  python -X utf8 -m unittest discover -s scripts/tests -p "test_*.py"
"""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "qa"))
sys.path.insert(0, str(ROOT / "scripts" / "journal"))

import publish  # noqa: E402

TODAY = "2026-12-15"


def draft_text(slug: str, body: str = "온팜은 동네 약국에서 만날 수 있습니다.", extra: str = "", date_line: str = "date:\n") -> str:
    return (
        "---\n"
        f"title: 글 {slug}\n"
        "description: 시험에 쓰는 글입니다.\n"
        f"slug: {slug}\n"
        f"{date_line}"
        "sources:\n"
        "  - name: 온팜 누리집\n"
        "    url: https://onpharm.kr/\n"
        f"{extra}"
        "---\n\n"
        f"{body}\n"
    )


class PublishTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "content/journal").mkdir(parents=True)
        (self.root / "content/queue").mkdir(parents=True)
        self.addCleanup(self._tmp.cleanup)

    def put(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.write_text(text, encoding="utf-8", newline="")
        return path

    def run_cli(self, *args: str, env: dict[str, str] | None = None) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        clean = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
        clean.update(env or {})
        with mock.patch.dict(os.environ, clean, clear=True), redirect_stdout(out), redirect_stderr(err):
            code = publish.main(["--root", str(self.root), "--today", TODAY, *args])
        return code, out.getvalue() + err.getvalue()

    def tree(self) -> list[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in (self.root / "content").rglob("*.md"))

    def test_moves_first_queue_post_and_fills_date(self):
        self.put("content/queue/002-second.md", draft_text("second"))
        self.put("content/queue/001-first.md", draft_text("first"))
        code, text = self.run_cli()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.tree(), [f"content/journal/{TODAY}-first.md", "content/queue/002-second.md"])
        moved = (self.root / f"content/journal/{TODAY}-first.md").read_text(encoding="utf-8")
        self.assertEqual(moved, draft_text("first", date_line=f"date: {TODAY}\n"))
        self.assertIn("남은 대기 글: 1편", text)

    def test_second_run_publishes_the_next_one_then_nothing(self):
        self.put("content/queue/001-first.md", draft_text("first"))
        self.put("content/queue/002-second.md", draft_text("second"))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(self.tree(), [f"content/journal/{TODAY}-first.md", f"content/journal/{TODAY}-second.md"])
        code, text = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("대기 글이 없습니다", text)
        self.assertEqual(len(self.tree()), 2)

    def test_empty_queue_succeeds_and_changes_nothing(self):
        self.put("content/journal/2026-12-01-old.md", draft_text("old", date_line="date: 2026-12-01\n"))
        before = self.tree()
        code, text = self.run_cli()
        self.assertEqual(code, 0)
        self.assertIn("대기 글이 없습니다", text)
        self.assertEqual(self.tree(), before)

    def test_lint_failure_blocks_and_moves_nothing(self):
        bad = self.put("content/queue/001-bad.md", draft_text("bad", body="꾸준히 먹으면 병이 치료됩니다."))
        self.put("content/queue/002-good.md", draft_text("good"))
        original = bad.read_text(encoding="utf-8")
        code, text = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("[금지]", text)
        self.assertEqual(self.tree(), ["content/queue/001-bad.md", "content/queue/002-good.md"])
        self.assertEqual(bad.read_text(encoding="utf-8"), original)

    def test_broken_front_matter_blocks(self):
        self.put("content/queue/001-broken.md", "머리말이 없는 글\n")
        self.put("content/queue/002-good.md", draft_text("good"))
        self.assertEqual(self.run_cli()[0], 1)
        self.assertEqual(self.tree(), ["content/queue/001-broken.md", "content/queue/002-good.md"])

    def test_dry_run_moves_nothing(self):
        self.put("content/queue/001-first.md", draft_text("first"))
        code, text = self.run_cli("--dry-run")
        self.assertEqual(code, 0)
        self.assertIn("시험 실행", text)
        self.assertEqual(self.tree(), ["content/queue/001-first.md"])

    def test_draft_in_queue_is_skipped(self):
        self.put("content/queue/001-notyet.md", draft_text("notyet", extra="draft: true\n"))
        self.put("content/queue/002-ready.md", draft_text("ready"))
        code, text = self.run_cli()
        self.assertEqual(code, 0, text)
        self.assertIn("건너뜀", text)
        self.assertEqual(self.tree(), [f"content/journal/{TODAY}-ready.md", "content/queue/001-notyet.md"])

    def test_existing_date_is_replaced_and_missing_date_is_inserted(self):
        self.put("content/queue/001-a.md", draft_text("a", date_line="date: 2020-01-01\n"))
        self.assertEqual(self.run_cli()[0], 0)
        self.assertIn(f"\ndate: {TODAY}\n", (self.root / f"content/journal/{TODAY}-a.md").read_text(encoding="utf-8"))
        self.put("content/queue/002-b.md", draft_text("b", date_line=""))
        self.assertEqual(self.run_cli()[0], 0)
        text = (self.root / f"content/journal/{TODAY}-b.md").read_text(encoding="utf-8")
        self.assertIn(f"slug: b\ndate: {TODAY}\nsources:", text)

    def test_windows_line_endings_are_normalised(self):
        self.put("content/queue/001-crlf.md", draft_text("crlf").replace("\n", "\r\n"))
        self.assertEqual(self.run_cli()[0], 0)
        data = (self.root / f"content/journal/{TODAY}-crlf.md").read_bytes()
        self.assertNotIn(b"\r", data)
        self.assertIn(f"date: {TODAY}\n".encode(), data)

    def test_duplicate_slug_blocks(self):
        self.put("content/journal/2026-12-01-same.md", draft_text("same", date_line="date: 2026-12-01\n"))
        self.put("content/queue/001-same.md", draft_text("same"))
        code, text = self.run_cli()
        self.assertEqual(code, 1)
        self.assertIn("겹칩니다", text)
        self.assertEqual(len(self.tree()), 2)
        self.assertTrue((self.root / "content/queue/001-same.md").exists())

    def test_bad_list_or_bad_date_stops_with_code_2(self):
        self.put("content/queue/001-first.md", draft_text("first"))
        broken = self.root / "broken.json"
        broken.write_text("{", encoding="utf-8")
        self.assertEqual(self.run_cli("--banned", str(broken))[0], 2)
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = publish.main(["--root", str(self.root), "--today", "2026-13-40"])
        self.assertEqual(code, 2)
        self.assertEqual(self.tree(), ["content/queue/001-first.md"])

    def test_github_outputs(self):
        self.put("content/queue/001-first.md", draft_text("first"))
        out_file = self.root / "gh_output.txt"
        summary = self.root / "gh_summary.md"
        code, _ = self.run_cli(env={"GITHUB_OUTPUT": str(out_file), "GITHUB_STEP_SUMMARY": str(summary)})
        self.assertEqual(code, 0)
        pairs = dict(line.split("=", 1) for line in out_file.read_text(encoding="utf-8").splitlines())
        self.assertEqual(pairs["published"], "true")
        self.assertEqual(pairs["slug"], "first")
        self.assertEqual(pairs["date"], TODAY)
        self.assertEqual(pairs["target"], f"content/journal/{TODAY}-first.md")
        self.assertIn("게시했습니다", summary.read_text(encoding="utf-8"))

    def test_today_is_korean_date(self):
        self.assertRegex(publish.today_kst(), r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(publish.KST.utcoffset(None).total_seconds(), 9 * 3600)


if __name__ == "__main__":
    unittest.main()
