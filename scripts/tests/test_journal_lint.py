# -*- coding: utf-8 -*-
"""점검 스크립트(scripts/qa/journal_lint.py) 시험.

돌리는 법(저장소 폴더에서):
  python -X utf8 -m unittest discover -s scripts/tests -p "test_*.py"

통과해야 하는 가짜 원고와 걸려야 하는 가짜 원고를 함께 넣어 본다. 실제 목록(journal_banned.json)으로 돌린다.
"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "qa"))

import journal_lint as lint  # noqa: E402

RULES = lint.load_rules()

GOOD_HEAD = """---
title: 동네 약국에서 만나는 온팜
description: 온팜을 동네 약국에서 만나는 방법을 적었습니다.
slug: meet-onpharm
date: 2026-12-15
keywords: [동네 약국, 온팜]
sources:
  - name: 온팜 누리집
    url: https://onpharm.kr/
---
"""
GOOD_BODY = """
온팜은 동네 약국에서 만날 수 있습니다.

## 만나는 방법

가까운 참여 약국에 들러 주세요. [온팜 첫 화면](https://onpharm.kr/)에서 안내를 볼 수 있습니다.
"""


def post(body: str = GOOD_BODY, head: str = GOOD_HEAD) -> str:
    return head + body


def check(text: str, kind: str = "journal"):
    problems, notes, _meta = lint.lint_text(text, kind, RULES, ROOT)
    return problems, notes


def names(text: str, kind: str = "journal") -> set[tuple[str, str]]:
    return {(p.level, p.name) for p in check(text, kind)[0]}


class PassingPosts(unittest.TestCase):
    def test_clean_post_passes(self):
        self.assertEqual(check(post())[0], [])

    def test_queue_post_may_leave_date_empty(self):
        text = post(head=GOOD_HEAD.replace("date: 2026-12-15\n", "date:\n"))
        self.assertEqual(check(text, "queue")[0], [])
        self.assertIn(("format", "date"), names(text, "journal"))

    def test_caution_word_passes_only_with_reason(self):
        body = GOOD_BODY + "\n논문은 이 원료의 효과를 다루지 않았습니다.\n"
        self.assertIn(("caution", "효과"), names(post(body)))
        allowed = GOOD_HEAD.replace("---\n", "---\nallow:\n  - word: 효과\n    reason: 제품과 무관한 논문 인용\n", 1)
        problems, notes = check(post(body, allowed))
        self.assertEqual(problems, [])
        self.assertTrue(any("효과" in n for n in notes))

    def test_exception_words_pass(self):
        body = GOOD_BODY + "\n조선 후기의 기록입니다. 한방울씩 담았습니다. 낮 최고 기온이 올랐습니다. 한약국 이야기입니다.\n"
        self.assertEqual(check(post(body))[0], [])

    def test_honorific_and_group_names_pass_tone(self):
        body = GOOD_BODY + "\n한약사님이 안내합니다. 한약사회와 한약사협회의 자료입니다.\n"
        allowed = GOOD_HEAD.replace("---\n", "---\nallow:\n  - word: 한약사\n    reason: 약국에서 안내하는 분을 가리킴\n", 1)
        self.assertEqual(check(post(body, allowed))[0], [])

    def test_link_address_is_not_checked_but_link_text_is(self):
        ok = GOOD_BODY + "\n[자료 보기](https://example.com/치료-예방)\n"
        self.assertEqual(check(post(ok))[0], [])
        bad = GOOD_BODY + "\n[치료 자료](https://example.com/a)\n"
        self.assertIn(("banned", "치료"), names(post(bad)))

    def test_repo_content_passes(self):
        reports = lint.lint_tree(ROOT, RULES)
        self.assertEqual([r.rel for r in reports if not r.ok], [])


class BannedWords(unittest.TestCase):
    CASES = {
        "꾸준히 먹으면 병이 치료됩니다.": "치료",
        "감기 예방에 좋습니다.": "예방",
        "증상 완화를 기대합니다.": "완화",
        "항암 작용이 알려져 있습니다.": "항암",
        "항염 작용이 있습니다.": "항염",
        "몸속 해독을 돕습니다.": "해독",
        "만병통치로 알려진 열매입니다.": "만병통치",
        "만병 통치로 알려진 열매입니다.": "만병통치",
        "당뇨가 있는 분께 권합니다.": "당뇨",
        "암에 걸린 분도 찾습니다.": "암",
        "위암 이야기입니다.": "암 종류",
        "먹어 보니 몸이 가볍습니다.": "먹어 보니",
        "생생한 후기를 모았습니다.": "후기",
        "한약사 추천 제품입니다.": "전문가 추천",
        "약사 추천 제품입니다.": "전문가 추천",
        "한약사님이 직접 고른 제품입니다.": "전문가 추천",
        "약국에서 추천하는 제품입니다.": "기관이나 단체의 추천",
        "국내 최고 품질입니다.": "최고",
        "국내 유일의 제품입니다.": "유일",
        "타사 제품과 다릅니다.": "타사",
        "다른 제품보다 진합니다.": "다른 제품과 비교",
        "특허 기술로 만들었습니다.": "특허 기술",
        "우리 기술로 발효했습니다.": "우리 기술로 발효",
        "자체 발효 공정입니다.": "자체 발효",
        "한방 원료를 담았습니다.": "한방",
        "공진단처럼 챙기세요.": "공진단",
        "한약 대신 드세요.": "약 대신",
    }

    def test_each_banned_sentence_fails(self):
        for sentence, name in self.CASES.items():
            with self.subTest(sentence=sentence):
                self.assertIn(("banned", name), names(post(GOOD_BODY + "\n" + sentence + "\n")))

    def test_banned_word_in_title_description_keywords_and_source_name(self):
        self.assertIn(("banned", "치료"), names(post(head=GOOD_HEAD.replace("title: 동네", "title: 치료 동네"))))
        self.assertIn(("banned", "예방"), names(post(head=GOOD_HEAD.replace("description: 온팜을", "description: 예방 온팜을"))))
        self.assertIn(("banned", "당뇨"), names(post(head=GOOD_HEAD.replace("[동네 약국, 온팜]", "[당뇨, 온팜]"))))
        self.assertIn(("banned", "염증"), names(post(head=GOOD_HEAD.replace("name: 온팜 누리집", "name: 염증 연구 논문"))))

    def test_banned_word_cannot_be_allowed(self):
        head = GOOD_HEAD.replace("---\n", "---\nallow:\n  - word: 치료\n    reason: 꼭 써야 하는 말이라서\n", 1)
        found = names(post(GOOD_BODY + "\n치료 이야기입니다.\n", head))
        self.assertIn(("banned", "치료"), found)
        self.assertIn(("format", "allow"), found)

    def test_markdown_marks_do_not_hide_a_word(self):
        self.assertIn(("banned", "치료"), names(post(GOOD_BODY + "\n**치**료에 좋습니다.\n")))


class CautionAndTone(unittest.TestCase):
    def test_caution_words_fail_without_allow(self):
        for sentence, name in {
            "효능이 알려져 있습니다.": "효능",
            "몸이 개선됩니다.": "개선",
            "면역 이야기입니다.": "면역",
            "다이어트 중에도 좋습니다.": "다이어트",
            "약사가 안내합니다.": "약사",
            "택배로 보내 드립니다.": "택배",
        }.items():
            with self.subTest(sentence=sentence):
                self.assertIn(("caution", name), names(post(GOOD_BODY + "\n" + sentence + "\n")))

    def test_allow_needs_a_real_reason(self):
        head = GOOD_HEAD.replace("---\n", "---\nallow:\n  - word: 효과\n    reason: 필요\n", 1)
        found = names(post(GOOD_BODY + "\n효과 이야기입니다.\n", head))
        self.assertIn(("format", "allow"), found)
        self.assertIn(("caution", "효과"), found)

    def test_tone_rules(self):
        dash, arrow, lq, rq = chr(0x2014), chr(0x2192), chr(0x201C), chr(0x201D)
        for sentence, name in {
            f"온팜 {dash} 동네 약국의 브랜드": "줄표",
            f"약국 {arrow} 상담": "화살표",
            "약국 -> 상담": "화살표",
            f"{lq}켜집니다{rq}라고 적었습니다.": "둥근 따옴표",
            "약이 아니라 식품입니다.": "가 아니라",
            "한약사 한 분이 안내합니다.": "한약사님",
            "노니베리 앰플을 소개합니다.": "제품 이름",
            "보이지" + chr(0x200B) + " 않는 글자": "보이지 않는 글자",
        }.items():
            with self.subTest(sentence=sentence):
                self.assertIn(("tone", name), names(post(GOOD_BODY + "\n" + sentence + "\n")))

    def test_product_name_with_prefix_passes(self):
        self.assertNotIn(("tone", "제품 이름"), names(post(GOOD_BODY + "\n발효 노니베리 앰플을 소개합니다.\n")))

    def test_invisible_character_cannot_split_a_banned_word(self):
        self.assertIn(("banned", "치료"), names(post(GOOD_BODY + "\n치" + chr(0x200B) + "료에 좋습니다.\n")))


class FormatRules(unittest.TestCase):
    def test_missing_sources_fails(self):
        head = GOOD_HEAD.replace("sources:\n  - name: 온팜 누리집\n    url: https://onpharm.kr/\n", "")
        self.assertIn(("format", "sources"), names(post(head=head)))

    def test_empty_title_or_description_fails(self):
        self.assertIn(("format", "title"), names(post(head=GOOD_HEAD.replace("title: 동네 약국에서 만나는 온팜", "title:"))))
        self.assertIn(("format", "description"), names(post(head=GOOD_HEAD.replace("description: 온팜을 동네 약국에서 만나는 방법을 적었습니다.", "description: ''"))))

    def test_bad_slug_date_source_and_unknown_key_fail(self):
        self.assertIn(("format", "slug"), names(post(head=GOOD_HEAD.replace("slug: meet-onpharm", "slug: Meet_OnPharm"))))
        self.assertIn(("format", "date"), names(post(head=GOOD_HEAD.replace("2026-12-15", "2026-02-30"))))
        self.assertIn(("format", "sources"), names(post(head=GOOD_HEAD.replace("https://onpharm.kr/", "onpharm.kr"))))
        self.assertIn(("format", "author"), names(post(head=GOOD_HEAD.replace("slug:", "author: 누군가\nslug:"))))

    def test_body_rules(self):
        self.assertIn(("format", "본문"), names(post(body="\n")))
        self.assertIn(("format", "HTML"), names(post(GOOD_BODY + "\n<b>굵게</b>\n")))
        self.assertIn(("format", "HTML"), names(post(GOOD_BODY + "\n<!-- 메모 -->\n")))
        self.assertIn(("format", "제목 단계"), names(post(GOOD_BODY + "\n# 큰 제목\n")))

    def test_broken_front_matter_fails_with_line(self):
        problems, _ = check("---\ntitle: 온팜: 이야기\n---\n본문\n")
        self.assertEqual([(p.level, p.name, p.line) for p in problems], [("format", "머리말", 2)])

    def test_problem_line_numbers_point_at_the_sentence(self):
        text = post(GOOD_BODY + "\n치료 이야기입니다.\n")
        line = text.split("\n").index("치료 이야기입니다.") + 1
        self.assertIn(line, [p.line for p in check(text)[0] if p.name == "치료"])


class TreeAndCli(unittest.TestCase):
    def make_tree(self, tmp: str, files: dict[str, str]) -> Path:
        root = Path(tmp)
        for rel, text in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="")
        return root

    def run_cli(self, *args: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = lint.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def test_duplicate_slug_across_folders_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_tree(tmp, {
                "content/journal/2026-12-15-meet-onpharm.md": post(),
                "content/queue/001-again.md": post(head=GOOD_HEAD.replace("date: 2026-12-15\n", "")),
            })
            reports = lint.lint_tree(root, RULES)
            self.assertTrue(all(any(p.name == "slug" for p in r.problems) for r in reports))
            code, text = self.run_cli("--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("겹칩니다", text)

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_tree(tmp, {"content/journal/2026-12-15-meet-onpharm.md": post()})
            self.assertEqual(self.run_cli("--root", str(root))[0], 0)
            (root / "content/queue").mkdir(parents=True)
            (root / "content/queue/001-bad.md").write_text(
                post(GOOD_BODY + "\n치료에 좋습니다.\n", GOOD_HEAD.replace("meet-onpharm", "bad-one")), encoding="utf-8")
            code, text = self.run_cli("--root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("[금지]", text)
            broken = root / "banned.json"
            broken.write_text("{ 깨진 목록", encoding="utf-8")
            self.assertEqual(self.run_cli("--root", str(root), "--banned", str(broken))[0], 2)

    def test_list_file_tolerates_trailing_comma_and_rejects_bad_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "list.json"
            path.write_text('{"banned": [{"word": "가나다", "reason": "시험, 쉼표가 든 까닭",},], "caution": [], "tone": [],}', encoding="utf-8")
            rules = lint.load_rules(path)
            self.assertEqual([r.name for r in rules["banned"]], ["가나다"])
            for bad in (
                '{"banned": [{"word": "가", "reason": ""}], "caution": [], "tone": []}',
                '{"banned": [{"pattern": "가", "reason": "이름 없음"}], "caution": [], "tone": []}',
                '{"banned": [{"name": "빈 글", "pattern": "x*", "reason": "빈 글에도 걸림"}], "caution": [], "tone": []}',
                '{"banned": [], "caution": []}',
            ):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaises(lint.ConfigError):
                    lint.load_rules(path)

    def test_every_rule_has_a_reason(self):
        data = json.loads(lint._strip_trailing_commas((ROOT / "scripts/qa/journal_banned.json").read_text(encoding="utf-8")))
        for level in ("banned", "caution", "tone"):
            self.assertTrue(data[level])
            for entry in data[level]:
                self.assertTrue(entry.get("reason", "").strip(), entry)


class SharedFrontMatterCases(unittest.TestCase):
    """사이트 쪽 읽기(app/lib/journal/frontmatter.mjs)와 같은 결과여야 한다. 같은 파일을 node 시험도 읽는다."""

    def test_cases(self):
        cases = json.loads((ROOT / "scripts/tests/frontmatter_cases.json").read_text(encoding="utf-8"))["cases"]
        self.assertGreater(len(cases), 10)
        for case in cases:
            with self.subTest(case=case["name"]):
                if case.get("error"):
                    with self.assertRaises(lint.FrontmatterError):
                        lint.parse_document(case["text"])
                else:
                    doc = lint.parse_document(case["text"])
                    self.assertEqual(doc["meta"], case["meta"])
                    self.assertEqual("\n".join(doc["body_lines"]), case["body"])


if __name__ == "__main__":
    unittest.main()
