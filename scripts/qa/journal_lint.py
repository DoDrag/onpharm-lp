#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""온팜 이야기(글 창고) 원고 점검.

무엇을 보나
  1. 형식   머리말 칸(title, description, slug, date, keywords, sources, cover, draft, allow)과 본문 꼴
  2. 금지   scripts/qa/journal_banned.json 의 banned 목록. 하나라도 있으면 실패
  3. 주의   같은 파일의 caution 목록. 머리말 allow 에 까닭을 적은 낱말만 통과
  4. 말투   같은 파일의 tone 목록(줄표, 화살표, 둥근 따옴표 등). 있으면 실패

쓰는 법
  python -X utf8 scripts/qa/journal_lint.py                 content/journal 과 content/queue 전체
  python -X utf8 scripts/qa/journal_lint.py 파일.md ...      고른 파일만(slug 겹침은 전체와 견줌)

끝나는 값
  0 통과   1 걸린 곳 있음   2 목록 파일이나 쓰는 법이 잘못됨(이때도 게시는 멈춘다)

표준 라이브러리만 쓴다(깃허브 작업에서 따로 설치할 것이 없다).
머리말은 YAML 을 닮은 좁은 문법만 받는다. 사이트 쪽 app/lib/journal/frontmatter.mjs 와 규칙이 같아야 하며,
둘이 같은지는 scripts/tests/frontmatter_cases.json 으로 양쪽에서 시험한다.
"""
from __future__ import annotations

import argparse
import bisect
import datetime
import html
import json
import os
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LIST = Path(__file__).resolve().with_name("journal_banned.json")

ALLOWED_KEYS = ("title", "description", "slug", "date", "keywords", "sources", "cover", "draft", "allow")
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SLUG_MAX = 80
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(r"^https?://[^\s<>\"']+$")
ALLOW_REASON_MIN = 5

LEVEL_LABEL = {"format": "형식", "banned": "금지", "caution": "주의", "tone": "말투"}


class ConfigError(Exception):
    """목록 파일이나 실행 방법이 잘못됐을 때. 점검을 믿을 수 없으므로 통과시키지 않는다."""


class FrontmatterError(Exception):
    def __init__(self, line: int, message: str):
        super().__init__(message)
        self.line = line
        self.message = message


# ---------------------------------------------------------------------------
# 머리말 읽기 (좁은 문법)
# ---------------------------------------------------------------------------

_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?:[ \t]+(.*))?$", re.S)
_PLAIN_BAD_START = set("[]{}&*!|>%@`,?")
_WS = " \t"  # 머리말에서 공백으로 보는 글자. 사이트 쪽 읽기와 맞추려고 빈칸과 탭만 본다.


def _trim(s: str) -> str:
    return s.strip(_WS)


def _rtrim(s: str) -> str:
    return s.rstrip(_WS)


def _lead_of(s: str) -> str:
    return s[: len(s) - len(s.lstrip(_WS))]


def split_front_matter(text: str) -> tuple[list[tuple[int, str]], list[str], int]:
    """(머리말 줄[(줄 번호, 글)], 본문 줄, 본문 첫 줄의 줄 번호)"""
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if not lines or _rtrim(lines[0]) != "---":
        raise FrontmatterError(1, "첫 줄은 --- 여야 합니다(머리말의 시작).")
    end = None
    for i in range(1, len(lines)):
        if _rtrim(lines[i]) == "---":
            end = i
            break
    if end is None:
        raise FrontmatterError(1, "머리말을 닫는 --- 줄이 없습니다.")
    fm = [(i + 1, lines[i]) for i in range(1, end)]
    return fm, lines[end + 1:], end + 2


def _parse_quoted(s: str, line: int) -> tuple[str, str]:
    """따옴표로 시작하는 값. (값, 닫는 따옴표 뒤에 남은 글)"""
    quote = s[0]
    out: list[str] = []
    i = 1
    n = len(s)
    while i < n:
        c = s[i]
        if quote == '"':
            if c == "\\":
                if i + 1 < n and s[i + 1] in '"\\':
                    out.append(s[i + 1])
                    i += 2
                    continue
                raise FrontmatterError(line, '큰따옴표 안의 역빗금은 \\" 와 \\\\ 두 가지만 씁니다.')
            if c == '"':
                return "".join(out), s[i + 1:]
        else:
            if c == "'":
                if i + 1 < n and s[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                return "".join(out), s[i + 1:]
        out.append(c)
        i += 1
    raise FrontmatterError(line, "따옴표가 닫히지 않았습니다.")


def _check_plain(s: str, line: int) -> str:
    if s[0] in _PLAIN_BAD_START or s == "-" or s.startswith("- "):
        raise FrontmatterError(line, f"'{s[0]}' 로 시작하는 값은 따옴표로 감싸 주세요.")
    if " #" in s:
        raise FrontmatterError(line, "값 안의 ' #' 는 주석으로 읽힐 수 있습니다. 값을 따옴표로 감싸 주세요.")
    if ": " in s or s.endswith(":"):
        raise FrontmatterError(line, "값 안에 ': ' 이 있습니다. 값을 따옴표로 감싸 주세요.")
    return s


def _parse_inline_list(s: str, line: int) -> list[str]:
    items: list[str] = []
    i = 1
    n = len(s)
    expect_item = True
    closed = False
    while i < n:
        c = s[i]
        if c in " \t":
            i += 1
            continue
        if c == "]":
            if expect_item and items:
                raise FrontmatterError(line, "목록의 마지막 쉼표 뒤가 비어 있습니다.")
            closed = True
            i += 1
            break
        if not expect_item:
            if c == ",":
                expect_item = True
                i += 1
                continue
            raise FrontmatterError(line, "목록의 항목 사이에는 쉼표를 둡니다.")
        if c == ",":
            raise FrontmatterError(line, "목록에 빈 항목이 있습니다.")
        if c in "\"'":
            value, rest = _parse_quoted(s[i:], line)
            i = n - len(rest)
            items.append(value)
        else:
            j = i
            while j < n and s[j] not in ",]":
                j += 1
            raw = _trim(s[i:j])
            if raw == "":
                raise FrontmatterError(line, "목록에 빈 항목이 있습니다.")
            items.append(_check_plain(raw, line))
            i = j
        expect_item = False
    if not closed:
        raise FrontmatterError(line, "목록을 닫는 ] 가 없습니다.")
    rest = _trim(s[i:])
    if rest and not rest.startswith("#"):
        raise FrontmatterError(line, "] 뒤에 글이 더 있습니다.")
    return items


def _parse_value(rest: str | None, line: int, allow_list: bool) -> Any:
    s = _trim(rest or "")
    if s == "" or s.startswith("#"):
        return ""
    if s[0] in "\"'":
        value, tail = _parse_quoted(s, line)
        tail = _trim(tail)
        if tail and not tail.startswith("#"):
            raise FrontmatterError(line, "닫는 따옴표 뒤에 글이 더 있습니다.")
        return value
    if s[0] == "[":
        if not allow_list:
            raise FrontmatterError(line, "여기에는 [ ] 목록을 쓸 수 없습니다.")
        return _parse_inline_list(s, line)
    if s == "true":
        return True
    if s == "false":
        return False
    return _check_plain(s, line)


def parse_front_matter(fm_lines: list[tuple[int, str]]) -> tuple[dict[str, Any], dict[Any, int]]:
    """머리말 줄을 읽어 (값, 줄 번호 표) 를 돌려준다.

    줄 번호 표의 열쇠: 칸 이름 / (칸 이름, 순번) / (칸 이름, 순번, 안쪽 칸 이름)
    """
    meta: dict[str, Any] = {}
    pos: dict[Any, int] = {}
    n = len(fm_lines)
    i = 0
    while i < n:
        line_no, raw = fm_lines[i]
        stripped = _trim(raw)
        if stripped == "" or stripped.startswith("#"):
            i += 1
            continue
        if "\t" in _lead_of(raw):
            raise FrontmatterError(line_no, "들여쓰기에 탭을 쓰지 않습니다. 빈칸으로 맞춰 주세요.")
        if raw[0] == " ":
            raise FrontmatterError(line_no, "칸 이름은 줄의 맨 앞에서 시작합니다.")
        m = _KEY_RE.match(_rtrim(raw))
        if not m:
            raise FrontmatterError(line_no, "'칸 이름: 값' 꼴이 아닙니다.")
        key, rest = m.group(1), m.group(2)
        if key in meta:
            raise FrontmatterError(line_no, f"'{key}' 칸이 두 번 나옵니다.")
        pos[key] = line_no
        value = _parse_value(rest, line_no, allow_list=True)
        rest_text = _trim(rest or "")
        if not (rest_text == "" or rest_text.startswith("#")):
            meta[key] = value
            i += 1
            continue

        # 값 자리가 비었다(주석만 있어도 빈 것으로 본다). 아래에 '- 항목' 목록이 이어지는지 본다.
        items: list[Any] = []
        dash_indent: int | None = None
        current: dict[str, Any] | None = None
        j = i + 1
        while j < n:
            sub_no, sub_raw = fm_lines[j]
            body = _trim(sub_raw)
            if body == "" or body.startswith("#"):
                j += 1
                continue
            lead = _lead_of(sub_raw)
            if "\t" in lead:
                raise FrontmatterError(sub_no, "들여쓰기에 탭을 쓰지 않습니다. 빈칸으로 맞춰 주세요.")
            indent = len(lead)
            if body == "-" or body.startswith("- "):
                if dash_indent is None:
                    dash_indent = indent
                elif indent != dash_indent:
                    raise FrontmatterError(sub_no, "목록 항목의 들여쓰기가 서로 다릅니다.")
                content = _trim(body[1:])
                if content == "":
                    raise FrontmatterError(sub_no, "'-' 뒤가 비어 있습니다.")
                idx = len(items)
                km = _KEY_RE.match(content)
                if km:
                    current = {km.group(1): _parse_value(km.group(2), sub_no, allow_list=False)}
                    items.append(current)
                    pos[(key, idx)] = sub_no
                    pos[(key, idx, km.group(1))] = sub_no
                else:
                    current = None
                    items.append(_parse_value(content, sub_no, allow_list=False))
                    pos[(key, idx)] = sub_no
                j += 1
                continue
            if indent == 0:
                break  # 다음 칸
            if current is None or dash_indent is None or indent <= dash_indent:
                raise FrontmatterError(sub_no, "들여쓴 줄을 읽지 못했습니다. '- 항목' 이나 '칸 이름: 값' 꼴로 적어 주세요.")
            km = _KEY_RE.match(body)
            if not km:
                raise FrontmatterError(sub_no, "'칸 이름: 값' 꼴이 아닙니다.")
            if km.group(1) in current:
                raise FrontmatterError(sub_no, f"'{km.group(1)}' 칸이 한 항목 안에 두 번 나옵니다.")
            current[km.group(1)] = _parse_value(km.group(2), sub_no, allow_list=False)
            pos[(key, len(items) - 1, km.group(1))] = sub_no
            j += 1
        if items:
            kinds = {isinstance(x, dict) for x in items}
            if len(kinds) > 1:
                raise FrontmatterError(line_no, f"'{key}' 목록에 글과 묶음이 섞여 있습니다.")
            meta[key] = items
        else:
            meta[key] = ""
        i = j
    return meta, pos


def parse_document(text: str) -> dict[str, Any]:
    """원고 한 편을 머리말과 본문으로 나눠 읽는다."""
    fm_lines, body_lines, body_line = split_front_matter(text)
    meta, pos = parse_front_matter(fm_lines)
    return {"meta": meta, "pos": pos, "body_lines": body_lines, "body_line": body_line}


# ---------------------------------------------------------------------------
# 금지 표현 목록 읽기
# ---------------------------------------------------------------------------

@dataclass
class Rule:
    level: str            # banned / caution / tone
    name: str             # 화면에 보여 주는 이름(allow 에 적는 이름)
    regex: re.Pattern
    reason: str
    group: str = ""
    excepts: list[re.Pattern] = field(default_factory=list)
    raw: bool = False     # 다듬지 않은 원문에서도 찾는다(보이지 않는 글자 등)


def _strip_trailing_commas(src: str) -> str:
    """마지막 항목 뒤에 남긴 쉼표를 봐준다(문자열 안은 건드리지 않는다)."""
    out: list[str] = []
    in_str = False
    esc = False
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == ",":
            j = i + 1
            while j < n and src[j] in " \t\r\n":
                j += 1
            if j < n and src[j] in "]}":
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


def _word_to_regex(word: str) -> str:
    parts = [re.escape(p) for p in word.split()]
    return r"\s*".join(parts)


def load_rules(path: Path | None = None) -> dict[str, list[Rule]]:
    path = Path(path) if path else DEFAULT_LIST
    try:
        src = path.read_text(encoding="utf-8-sig")
    except OSError as e:
        raise ConfigError(f"금지 표현 목록을 열지 못했습니다: {path} ({e})")
    try:
        data = json.loads(_strip_trailing_commas(src))
    except json.JSONDecodeError as e:
        raise ConfigError(f"금지 표현 목록의 문법이 틀렸습니다: {path.name} {e.lineno}째 줄 근처 ({e.msg})")
    if not isinstance(data, dict):
        raise ConfigError("금지 표현 목록의 맨 바깥은 { } 묶음이어야 합니다.")
    rules: dict[str, list[Rule]] = {"banned": [], "caution": [], "tone": []}
    for level in rules:
        entries = data.get(level)
        if not isinstance(entries, list):
            raise ConfigError(f"금지 표현 목록에 '{level}' 목록이 없습니다.")
        seen: set[str] = set()
        for n, e in enumerate(entries, 1):
            where = f"{level} {n}번째 항목"
            if not isinstance(e, dict):
                raise ConfigError(f"{where}: {{ }} 묶음이 아닙니다.")
            word = e.get("word")
            pattern = e.get("pattern")
            if bool(word) == bool(pattern):
                raise ConfigError(f"{where}: word 와 pattern 가운데 하나만 적습니다.")
            reason = e.get("reason")
            if not isinstance(reason, str) or not reason.strip():
                raise ConfigError(f"{where}: reason(까닭)이 비어 있습니다.")
            name = e.get("name") or word
            if not isinstance(name, str) or not name.strip():
                raise ConfigError(f"{where}: pattern 을 쓰는 항목에는 name(보여 줄 이름)을 적습니다.")
            if name in seen:
                raise ConfigError(f"{where}: 이름 '{name}' 이 같은 목록에 두 번 있습니다.")
            seen.add(name)
            try:
                regex = re.compile(pattern if pattern else _word_to_regex(word), re.IGNORECASE)
            except re.error as err:
                raise ConfigError(f"{where}('{name}'): pattern 을 읽지 못했습니다 ({err}).")
            if regex.search(""):
                raise ConfigError(f"{where}('{name}'): 빈 글에도 걸리는 pattern 입니다.")
            excepts_raw = e.get("except") or []
            if not isinstance(excepts_raw, list) or not all(isinstance(x, str) and x for x in excepts_raw):
                raise ConfigError(f"{where}('{name}'): except 는 낱말 목록으로 적습니다.")
            excepts = [re.compile(_word_to_regex(x), re.IGNORECASE) for x in excepts_raw]
            rules[level].append(Rule(level=level, name=name, regex=regex, reason=reason.strip(),
                                     group=str(e.get("group") or ""), excepts=excepts, raw=bool(e.get("raw"))))
    return rules


# ---------------------------------------------------------------------------
# 글을 '화면에 보이는 글' 로 다듬기
# ---------------------------------------------------------------------------

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_HTML_TAG_RE = re.compile(r"</?[A-Za-z][^>\n]*>")
_AUTOLINK_RE = re.compile(r"<((?:https?://|mailto:)[^>\s]+)>")
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(\s*<?[^)\s>]*>?(?:\s+[\"']([^\"']*)[\"'])?\s*\)")
_LINK_RE = re.compile(r"\[([^\]]*)\]\(\s*<?[^)\s>]*>?(?:\s+[\"']([^\"']*)[\"'])?\s*\)")
_REFLINK_RE = re.compile(r"\[([^\]]*)\]\[[^\]]*\]")
_REFDEF_RE = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*\S+")
_FENCE_RE = re.compile(r"^\s{0,3}(```|~~~)")


def plain_line(line: str) -> str:
    """마크다운 기호를 걷어 내 독자가 보게 될 글에 가깝게 만든다(줄 수는 그대로)."""
    s = unicodedata.normalize("NFC", line)
    s = _AUTOLINK_RE.sub(r"\1", s)
    s = _IMAGE_RE.sub(lambda m: " ".join(x for x in m.groups() if x), s)
    s = _LINK_RE.sub(lambda m: " ".join(x for x in m.groups() if x), s)
    s = _REFLINK_RE.sub(r"\1", s)
    s = _REFDEF_RE.sub("", s)
    s = _HTML_TAG_RE.sub("", s)
    s = html.unescape(s)
    s = re.sub(r"[*_~`]", "", s)
    s = s.translate(_INVISIBLE)
    s = re.sub(r"[ \t\u00a0\u3000]+", " ", s)
    return s


@dataclass
class Segment:
    label: str            # 어디의 글인지(제목, 본문 등)
    lines: list[str]      # 줄 단위 글
    first_line: int       # 첫 줄의 파일 줄 번호


@dataclass
class Problem:
    level: str            # format / banned / caution / tone
    line: int
    name: str
    message: str
    excerpt: str = ""


@dataclass
class FileReport:
    path: Path
    rel: str
    kind: str
    problems: list[Problem] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    parsed: bool = False

    @property
    def ok(self) -> bool:
        return not self.problems


def _find_hits(rule: Rule, text: str) -> list[tuple[int, int]]:
    hits = [(m.start(), m.end()) for m in rule.regex.finditer(text) if m.end() > m.start()]
    if hits and rule.excepts:
        spans: list[tuple[int, int]] = []
        for ex in rule.excepts:
            spans.extend((m.start(), m.end()) for m in ex.finditer(text))
        hits = [h for h in hits if not any(s <= h[0] and h[1] <= e for s, e in spans)]
    return hits


def _excerpt(text: str, start: int, end: int, pad: int = 14) -> str:
    a = max(0, start - pad)
    b = min(len(text), end + pad)
    cut = text[a:b].replace("\n", " ").strip()
    return ("…" if a > 0 else "") + cut + ("…" if b < len(text) else "")


def check_segment(seg: Segment, rules: dict[str, list[Rule]], allowed: dict[str, str],
                  used_allow: set[str]) -> list[Problem]:
    plain_lines = [plain_line(x) for x in seg.lines]
    raw_lines = [unicodedata.normalize("NFC", x) for x in seg.lines]

    def joined(lines: list[str]) -> tuple[str, list[int]]:
        starts = []
        total = 0
        for ln in lines:
            starts.append(total)
            total += len(ln) + 1
        return "\n".join(lines), starts

    plain_text, plain_starts = joined(plain_lines)
    raw_text, raw_starts = joined(raw_lines)

    def line_of(starts: list[int], offset: int) -> int:
        return seg.first_line + bisect.bisect_right(starts, offset) - 1

    problems: list[Problem] = []
    banned_spans: list[tuple[int, int]] = []
    seen: set[tuple[str, int, str]] = set()

    def add(level: str, rule: Rule, text: str, starts: list[int], s: int, e: int, message: str) -> None:
        ln = line_of(starts, s)
        key = (level, ln, rule.name)
        if key in seen:
            return
        seen.add(key)
        problems.append(Problem(level=level, line=ln, name=rule.name, message=message,
                                excerpt=f"{seg.label}: {_excerpt(text, s, e)}"))

    for rule in rules["banned"]:
        for s, e in _find_hits(rule, plain_text):
            banned_spans.append((s, e))
            add("banned", rule, plain_text, plain_starts, s, e, rule.reason)

    for rule in rules["caution"]:
        for s, e in _find_hits(rule, plain_text):
            if any(bs <= s and e <= be for bs, be in banned_spans):
                continue  # 이미 금지로 걸린 자리
            if rule.name in allowed:
                used_allow.add(rule.name)
                continue
            add("caution", rule, plain_text, plain_starts, s, e,
                rule.reason + " 꼭 써야 하면 머리말 allow 에 이 낱말과 까닭을 적습니다.")

    for rule in rules["tone"]:
        for s, e in _find_hits(rule, plain_text):
            add("tone", rule, plain_text, plain_starts, s, e, rule.reason)
        if rule.raw:
            for s, e in _find_hits(rule, raw_text):
                add("tone", rule, raw_text, raw_starts, s, e, rule.reason)
    return problems


# ---------------------------------------------------------------------------
# 한 편 점검
# ---------------------------------------------------------------------------

def _valid_date(s: str) -> bool:
    if not DATE_RE.match(s):
        return False
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def validate_meta(meta: dict[str, Any], pos: dict[Any, int], kind: str, root: Path) -> list[Problem]:
    out: list[Problem] = []

    def bad(key: Any, name: str, msg: str) -> None:
        out.append(Problem("format", pos.get(key, pos.get(name, 1)), name, msg))

    for key in meta:
        if key not in ALLOWED_KEYS:
            bad(key, key, f"모르는 칸입니다. 쓸 수 있는 칸: {', '.join(ALLOWED_KEYS)}")

    for key in ("title", "description"):
        v = meta.get(key, "")
        if not isinstance(v, str) or not v.strip():
            bad(key, key, f"{key} 이(가) 비어 있습니다.")

    slug = meta.get("slug", "")
    if not isinstance(slug, str) or not slug:
        bad("slug", "slug", "slug 가 비어 있습니다.")
    elif not SLUG_RE.match(slug) or len(slug) > SLUG_MAX:
        bad("slug", "slug", f"slug 는 영문 소문자, 숫자, 하이픈(-)으로만 {SLUG_MAX}자 안에서 적습니다. 예: fermented-noni-story")

    draft = meta.get("draft", False)
    if draft == "":
        draft = False
    if not isinstance(draft, bool):
        bad("draft", "draft", "draft 는 true 또는 false 로 적습니다.")
        draft = False

    date = meta.get("date", "")
    if isinstance(date, str) and date:
        if not _valid_date(date):
            bad("date", "date", "date 는 2026-12-15 같은 꼴의 실제 날짜로 적습니다.")
    elif date != "":
        bad("date", "date", "date 는 2026-12-15 같은 꼴로 적습니다.")
    elif kind == "journal":
        bad("date", "date", "게시된 글(content/journal)에는 date 가 있어야 합니다.")

    kw = meta.get("keywords", "")
    if kw != "":
        if not isinstance(kw, list) or not all(isinstance(x, str) and x.strip() for x in kw):
            bad("keywords", "keywords", "keywords 는 목록으로 적습니다. 예: [발효 노니, 동네 약국]")

    sources = meta.get("sources", "")
    if not isinstance(sources, list) or not sources:
        bad("sources", "sources", "출처(sources)가 없습니다. 이름(name)과 주소(url)를 한 곳 이상 적습니다.")
    else:
        for i, s in enumerate(sources):
            if not isinstance(s, dict):
                bad(("sources", i), "sources", "출처는 '- name: 이름' 과 그 아래 'url: 주소' 꼴로 적습니다.")
                continue
            extra = [k for k in s if k not in ("name", "url")]
            if extra:
                bad(("sources", i), "sources", f"출처에는 name 과 url 만 적습니다(모르는 칸: {', '.join(extra)}).")
            name = s.get("name", "")
            url = s.get("url", "")
            if not isinstance(name, str) or not name.strip():
                bad(("sources", i), "sources", "출처의 이름(name)이 비어 있습니다.")
            if not isinstance(url, str) or not URL_RE.match(url):
                bad(("sources", i, "url"), "sources", "출처의 주소(url)는 https:// 또는 http:// 로 시작하는 주소로 적습니다.")

    cover = meta.get("cover", "")
    if cover != "":
        if not isinstance(cover, str):
            bad("cover", "cover", "cover 는 그림 주소 하나로 적습니다.")
        elif cover.startswith("/") and not cover.startswith("//"):
            target = root / "public" / cover.lstrip("/")
            if ".." in Path(cover).parts or not target.is_file():
                bad("cover", "cover", f"cover 그림을 찾지 못했습니다: public{cover}")
        elif not re.match(r"^https://[^\s<>\"']+$", cover):
            bad("cover", "cover", "cover 는 /journal/그림.jpg 처럼 public 폴더 안 주소나 https:// 주소로 적습니다.")

    allow = meta.get("allow", "")
    if allow != "":
        if not isinstance(allow, list) or not all(isinstance(x, dict) for x in allow):
            bad("allow", "allow", "allow 는 '- word: 낱말' 과 그 아래 'reason: 까닭' 꼴로 적습니다.")
        else:
            for i, a in enumerate(allow):
                extra = [k for k in a if k not in ("word", "reason")]
                if extra:
                    bad(("allow", i), "allow", f"allow 에는 word 와 reason 만 적습니다(모르는 칸: {', '.join(extra)}).")
                w = a.get("word", "")
                r = a.get("reason", "")
                if not isinstance(w, str) or not w.strip():
                    bad(("allow", i), "allow", "allow 의 낱말(word)이 비어 있습니다.")
                if not isinstance(r, str) or len(re.sub(r"\s", "", r)) < ALLOW_REASON_MIN:
                    bad(("allow", i, "reason"), "allow",
                        f"allow 의 까닭(reason)을 {ALLOW_REASON_MIN}자 이상으로 적습니다. 까닭 없는 허용은 통과하지 않습니다.")
    return out


def check_body_format(body_lines: list[str], body_line: int) -> list[Problem]:
    out: list[Problem] = []
    if not "".join(body_lines).strip():
        out.append(Problem("format", body_line, "본문", "본문이 비어 있습니다."))
        return out
    in_fence = False
    body_text = "\n".join(body_lines)
    for m in _HTML_COMMENT_RE.finditer(body_text):
        ln = body_line + body_text.count("\n", 0, m.start())
        out.append(Problem("format", ln, "HTML", "본문에 HTML 주석(<!-- -->)을 쓰지 않습니다. 저장소가 공개라 적어 둔 메모도 누구나 봅니다."))
    for i, raw in enumerate(body_lines):
        if _FENCE_RE.match(raw):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if re.match(r"^\s{0,3}#(\s|$)", raw):
            out.append(Problem("format", body_line + i, "제목 단계",
                               "본문의 소제목은 ## 부터 씁니다(# 하나는 글 제목 자리입니다)."))
        cleaned = _AUTOLINK_RE.sub("", raw)
        if _HTML_TAG_RE.search(cleaned):
            out.append(Problem("format", body_line + i, "HTML",
                               "본문에 HTML 태그를 쓰지 않습니다. 마크다운으로만 적어 주세요."))
    return out


def lint_text(text: str, kind: str, rules: dict[str, list[Rule]], root: Path | None = None) -> tuple[list[Problem], list[str], dict[str, Any]]:
    """원고 글 한 편을 점검한다. (걸린 곳, 알림, 머리말 값)"""
    root = Path(root) if root else REPO_ROOT
    try:
        doc = parse_document(text)
    except FrontmatterError as e:
        return [Problem("format", e.line, "머리말", e.message)], [], {}
    meta, pos = doc["meta"], doc["pos"]
    problems = validate_meta(meta, pos, kind, root)
    problems += check_body_format(doc["body_lines"], doc["body_line"])

    caution_names = {r.name for r in rules["caution"]}
    banned_names = {r.name for r in rules["banned"]}
    allowed: dict[str, str] = {}
    allow = meta.get("allow", "")
    if isinstance(allow, list):
        for i, a in enumerate(allow):
            if not isinstance(a, dict):
                continue
            w = a.get("word", "")
            r = a.get("reason", "")
            if not isinstance(w, str) or not w.strip():
                continue
            w = w.strip()
            if w in banned_names and w not in caution_names:
                problems.append(Problem("format", pos.get(("allow", i), 1), "allow",
                                        f"'{w}' 은(는) 금지 낱말이라 allow 로 풀 수 없습니다."))
            elif w not in caution_names:
                problems.append(Problem("format", pos.get(("allow", i), 1), "allow",
                                        f"'{w}' 은(는) 주의 목록에 없는 이름입니다. 점검 결과에 나온 이름을 그대로 적습니다."))
            elif isinstance(r, str) and len(re.sub(r"\s", "", r)) >= ALLOW_REASON_MIN:
                allowed[w] = r.strip()

    segments: list[Segment] = []
    for key, label in (("title", "제목"), ("description", "설명")):
        v = meta.get(key)
        if isinstance(v, str) and v:
            segments.append(Segment(label, [v], pos.get(key, 1)))
    kw = meta.get("keywords")
    if isinstance(kw, list):
        for i, v in enumerate(kw):
            if isinstance(v, str) and v:
                segments.append(Segment("핵심어", [v], pos.get(("keywords", i), pos.get("keywords", 1))))
    sources = meta.get("sources")
    if isinstance(sources, list):
        for i, s in enumerate(sources):
            if isinstance(s, dict) and isinstance(s.get("name"), str) and s["name"]:
                segments.append(Segment("출처 이름", [s["name"]], pos.get(("sources", i, "name"), pos.get(("sources", i), 1))))
    segments.append(Segment("본문", doc["body_lines"], doc["body_line"]))

    used_allow: set[str] = set()
    for seg in segments:
        problems += check_segment(seg, rules, allowed, used_allow)

    notes: list[str] = []
    for w, r in allowed.items():
        if w in used_allow:
            notes.append(f"허용 표시로 통과한 주의 낱말: '{w}' (까닭: {r})")
        else:
            notes.append(f"쓰이지 않은 허용 표시: '{w}' (글에 이 낱말이 없습니다. 지워도 됩니다.)")
    problems.sort(key=lambda p: (p.line, p.level, p.name))
    return problems, notes, meta


# ---------------------------------------------------------------------------
# 폴더 점검
# ---------------------------------------------------------------------------

def content_dirs(root: Path) -> dict[str, Path]:
    return {"journal": root / "content" / "journal", "queue": root / "content" / "queue"}


def md_files(d: Path) -> list[Path]:
    """폴더 바로 아래의 원고(.md)를 파일 이름순으로. 사이트 쪽(posts.mjs)과 같은 기준이다(확장자는 대소문자를 가리지 않음)."""
    if not d.is_dir():
        return []
    return sorted((p for p in d.iterdir() if p.is_file() and p.name.lower().endswith(".md")), key=lambda p: p.name)


def list_posts(root: Path) -> list[tuple[Path, str]]:
    out: list[tuple[Path, str]] = []
    for kind, d in content_dirs(root).items():
        for p in md_files(d):
            out.append((p, kind))
    return out


def kind_of(path: Path, root: Path, default: str = "queue") -> str:
    try:
        parent = path.resolve().parent
    except OSError:
        return default
    for kind, d in content_dirs(root).items():
        try:
            if parent == d.resolve():
                return kind
        except OSError:
            pass
    return default


def read_text(path: Path) -> str:
    data = path.read_bytes()
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise FrontmatterError(1, "파일이 UTF-8 로 저장되지 않았습니다. UTF-8 로 다시 저장해 주세요.")


def rel_name(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.name


def slug_table(root: Path) -> dict[str, list[str]]:
    """slug 마다 그 slug 를 쓰는 파일들. 읽지 못하는 파일은 건너뛴다(그 파일의 점검에서 따로 걸린다)."""
    table: dict[str, list[str]] = {}
    for path, _kind in list_posts(root):
        try:
            meta = parse_document(read_text(path))["meta"]
        except (FrontmatterError, OSError):
            continue
        slug = meta.get("slug")
        if isinstance(slug, str) and slug:
            table.setdefault(slug, []).append(rel_name(path, root))
    return table


def lint_file(path: Path, kind: str, rules: dict[str, list[Rule]], root: Path,
              slugs: dict[str, list[str]] | None = None, text: str | None = None) -> FileReport:
    rel = rel_name(path, root)
    report = FileReport(path=path, rel=rel, kind=kind)
    try:
        if text is None:
            text = read_text(path)
    except FrontmatterError as e:
        report.problems.append(Problem("format", e.line, "파일", e.message))
        return report
    except OSError as e:
        report.problems.append(Problem("format", 1, "파일", f"파일을 읽지 못했습니다 ({e})."))
        return report
    problems, notes, meta = lint_text(text, kind, rules, root)
    report.problems = problems
    report.notes = notes
    report.meta = meta
    report.parsed = bool(meta)
    slug = meta.get("slug") if meta else None
    if slugs is not None and isinstance(slug, str) and slug:
        others = [x for x in slugs.get(slug, []) if x != rel]
        if others:
            report.problems.append(Problem("format", 1, "slug",
                                           f"slug '{slug}' 가 다른 글과 겹칩니다: {', '.join(others)}"))
    return report


def lint_tree(root: Path, rules: dict[str, list[Rule]], only: list[Path] | None = None,
              default_kind: str = "queue") -> list[FileReport]:
    slugs = slug_table(root)
    if only:
        targets = [(p, kind_of(p, root, default_kind)) for p in only]
    else:
        targets = list_posts(root)
    return [lint_file(p, kind, rules, root, slugs) for p, kind in targets]


# ---------------------------------------------------------------------------
# 결과 보여 주기
# ---------------------------------------------------------------------------

def _gh_escape(s: str, prop: bool = False) -> str:
    s = s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    if prop:
        s = s.replace(":", "%3A").replace(",", "%2C")
    return s


def format_reports(reports: list[FileReport]) -> str:
    out: list[str] = []
    counts = {"format": 0, "banned": 0, "caution": 0, "tone": 0}
    failed = 0
    for rep in reports:
        if rep.ok and not rep.notes:
            continue
        out.append(rep.rel)
        for p in rep.problems:
            counts[p.level] += 1
            out.append(f"  [{LEVEL_LABEL[p.level]}] {p.line}째 줄 '{p.name}': {p.message}")
            if p.excerpt:
                out.append(f"         {p.excerpt}")
        for n in rep.notes:
            out.append(f"  [알림] {n}")
        out.append("")
        if not rep.ok:
            failed += 1
    total = sum(counts.values())
    if total:
        detail = ", ".join(f"{LEVEL_LABEL[k]} {v}" for k, v in counts.items() if v)
        out.append(f"결과: 실패. 걸린 곳 {total}건({detail}), 걸린 글 {failed}편 / 점검한 글 {len(reports)}편")
    else:
        out.append(f"결과: 통과. 점검한 글 {len(reports)}편")
    return "\n".join(out)


def print_github_annotations(reports: list[FileReport]) -> None:
    for rep in reports:
        for p in rep.problems:
            title = _gh_escape(f"{LEVEL_LABEL[p.level]}: {p.name}", prop=True)
            msg = _gh_escape(p.message + (f" ({p.excerpt})" if p.excerpt else ""))
            print(f"::error file={_gh_escape(rep.rel, prop=True)},line={p.line},title={title}::{msg}")


def reports_to_json(reports: list[FileReport]) -> str:
    return json.dumps(
        [{"file": r.rel, "kind": r.kind, "ok": r.ok, "notes": r.notes,
          "problems": [{"level": p.level, "line": p.line, "name": p.name, "message": p.message, "excerpt": p.excerpt}
                       for p in r.problems]} for r in reports],
        ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="온팜 이야기 원고 점검")
    ap.add_argument("files", nargs="*", help="점검할 원고(.md). 비우면 content/journal 과 content/queue 전체")
    ap.add_argument("--root", default=None, help="저장소 폴더(기본: 이 스크립트가 든 저장소)")
    ap.add_argument("--banned", default=None, help="금지 표현 목록 파일(기본: scripts/qa/journal_banned.json)")
    ap.add_argument("--kind", choices=["journal", "queue"], default="queue",
                    help="두 폴더 밖의 파일을 점검할 때 어떤 글로 볼지(기본 queue)")
    ap.add_argument("--json", action="store_true", help="결과를 JSON 으로 출력")
    args = ap.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    root = Path(args.root).resolve() if args.root else REPO_ROOT
    try:
        rules = load_rules(Path(args.banned) if args.banned else None)
        only = [Path(f) for f in args.files] if args.files else None
        if only:
            missing = [str(p) for p in only if not p.is_file()]
            if missing:
                raise ConfigError("파일을 찾지 못했습니다: " + ", ".join(missing))
        reports = lint_tree(root, rules, only, default_kind=args.kind)
    except ConfigError as e:
        print(f"점검을 시작하지 못했습니다: {e}", file=sys.stderr)
        return 2

    if args.json:
        print(reports_to_json(reports))
    else:
        print(format_reports(reports))
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print_github_annotations(reports)
    return 0 if all(r.ok for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
