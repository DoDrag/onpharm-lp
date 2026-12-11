#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""온팜 이야기 게시. 대기 글(content/queue) 가운데 파일 이름순으로 첫 편을 게시 폴더(content/journal)로 옮긴다.

하는 일
  1. content/queue 의 .md 를 파일 이름순으로 보고, draft: true 가 아닌 첫 편을 고른다.
  2. 그 글을 scripts/qa/journal_lint.py 로 점검한다. 걸리면 옮기지 않고 실패로 끝낸다.
  3. 머리말의 date 를 오늘(한국 날짜)로 채우고 content/journal/<날짜>-<slug>.md 로 옮긴다.

이 스크립트는 파일만 옮긴다. 커밋, 올리기, 배포는 .github/workflows/journal-publish.yml 이 한다.

쓰는 법
  python -X utf8 scripts/journal/publish.py --dry-run     옮기지 않고 무엇이 올라갈지만 보여 준다
  python -X utf8 scripts/journal/publish.py               실제로 옮긴다

끝나는 값
  0 한 편을 옮겼거나, 대기 글이 없어 할 일이 없음   1 점검에 걸려 옮기지 않음   2 목록 파일이나 쓰는 법이 잘못됨
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "qa"))

import journal_lint as lint  # noqa: E402  (위에서 경로를 더한 뒤에 불러야 한다)

KST = datetime.timezone(datetime.timedelta(hours=9))


def today_kst() -> str:
    return datetime.datetime.now(KST).date().isoformat()


@dataclass
class Result:
    status: str                 # published / would-publish / empty / blocked
    exit_code: int
    message: str
    source: str = ""            # 옮기기 전 파일(저장소 기준 경로)
    target: str = ""            # 옮긴 뒤 파일
    slug: str = ""
    title: str = ""
    date: str = ""
    remaining: int = 0          # 옮긴 뒤 남는 대기 글 수(초안 제외)
    skipped: tuple[str, ...] = ()
    report: str = ""            # 점검에 걸렸을 때의 자세한 내용


def set_date(text: str, date: str) -> str:
    """머리말의 date 줄만 바꾼다(없으면 slug 줄 아래에, slug 도 없으면 머리말 끝에 넣는다).

    그 밖의 글은 그대로 둔다. 다만 줄 끝은 LF 로 맞추고 파일 맨 앞의 BOM 은 뗀다(게시된 글의 꼴을 하나로 맞추려고).
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].rstrip(" \t") != "---":
        raise ValueError("머리말이 없습니다.")
    end = None
    for i in range(1, len(lines)):
        if lines[i].rstrip(" \t") == "---":
            end = i
            break
    if end is None:
        raise ValueError("머리말을 닫는 --- 줄이 없습니다.")
    new_line = f"date: {date}"
    for i in range(1, end):
        if re.match(r"^date:([ \t]|$)", lines[i]):
            lines[i] = new_line
            return "\n".join(lines)
    for i in range(1, end):
        if re.match(r"^slug:([ \t]|$)", lines[i]):
            lines.insert(i + 1, new_line)
            return "\n".join(lines)
    lines.insert(end, new_line)
    return "\n".join(lines)


def queue_files(root: Path) -> list[Path]:
    return lint.md_files(lint.content_dirs(root)["queue"])


def is_draft(path: Path) -> bool:
    """draft: true 인 대기 글인가. 머리말을 읽지 못하는 글은 초안으로 보지 않는다(점검에서 걸려 멈추게 한다)."""
    try:
        meta = lint.parse_document(lint.read_text(path))["meta"]
    except (lint.FrontmatterError, OSError):
        return False
    return meta.get("draft") is True


def publish(root: Path, rules: dict, date: str, dry_run: bool) -> Result:
    files = queue_files(root)
    skipped = tuple(lint.rel_name(p, root) for p in files if is_draft(p))
    candidates = [p for p in files if lint.rel_name(p, root) not in skipped]
    if not candidates:
        note = "대기 글이 없습니다. 할 일이 없어 그대로 끝냅니다."
        if skipped:
            note += f" (draft: true 라 건너뛴 글 {len(skipped)}편)"
        return Result("empty", 0, note, skipped=skipped)

    src = candidates[0]
    src_rel = lint.rel_name(src, root)
    remaining = len(candidates) - 1

    slugs = lint.slug_table(root)
    report = lint.lint_file(src, "queue", rules, root, slugs)
    if not report.ok:
        return Result("blocked", 1, f"점검에 걸려 게시하지 않았습니다: {src_rel}", source=src_rel,
                      skipped=skipped, remaining=len(candidates), report=lint.format_reports([report]))

    slug = report.meta["slug"]
    title = report.meta["title"]
    target = lint.content_dirs(root)["journal"] / f"{date}-{slug}.md"
    target_rel = lint.rel_name(target, root)
    if target.exists():
        return Result("blocked", 1, f"같은 이름의 게시 글이 이미 있습니다: {target_rel}", source=src_rel,
                      skipped=skipped, remaining=len(candidates))

    try:
        new_text = set_date(lint.read_text(src), date)
    except ValueError as e:
        return Result("blocked", 1, f"날짜를 채우지 못했습니다: {src_rel} ({e})", source=src_rel,
                      skipped=skipped, remaining=len(candidates))

    # 날짜를 채운 글을 '게시된 글' 기준으로 한 번 더 점검한다(게시 폴더에 들어갈 글 그대로).
    problems, _notes, _meta = lint.lint_text(new_text, "journal", rules, root)
    if problems:
        final = lint.FileReport(path=target, rel=target_rel, kind="journal", problems=problems)
        return Result("blocked", 1, f"날짜를 채운 뒤 점검에 걸려 게시하지 않았습니다: {src_rel}", source=src_rel,
                      skipped=skipped, remaining=len(candidates), report=lint.format_reports([final]))

    common = dict(source=src_rel, target=target_rel, slug=slug, title=title, date=date,
                  remaining=remaining, skipped=skipped)
    if dry_run:
        return Result("would-publish", 0, f"시험 실행입니다. 옮기지 않았습니다. 다음에 올라갈 글: {src_rel}", **common)

    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="") as f:
        f.write(new_text)
    src.unlink()
    return Result("published", 0, f"게시했습니다: {src_rel} 을(를) {target_rel} 로 옮겼습니다.", **common)


def _one_line(value: str) -> str:
    return re.sub(r"[\r\n]+", " ", value)


def write_github_files(result: Result, dry_run: bool) -> None:
    """깃허브 작업에서 다음 단계가 읽을 값과 실행 요약을 남긴다(로컬에서는 아무 일도 하지 않는다)."""
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        pairs = {
            "status": result.status,
            "published": "true" if result.status == "published" else "false",
            "source": result.source,
            "target": result.target,
            "slug": result.slug,
            "title": result.title,
            "date": result.date,
            "remaining": str(result.remaining),
        }
        with open(out, "a", encoding="utf-8") as f:
            for k, v in pairs.items():
                f.write(f"{k}={_one_line(v)}\n")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        lines = ["## 온팜 이야기 게시", "", result.message, ""]
        if result.status in ("published", "would-publish"):
            lines += [f"- 제목: {_one_line(result.title)}", f"- 주소: /journal/{result.slug}/",
                      f"- 게시 날짜: {result.date}", f"- 남은 대기 글: {result.remaining}편"]
            if dry_run:
                lines.append("- 시험 실행이라 저장소는 바뀌지 않았습니다.")
        if result.skipped:
            lines += ["", "draft: true 라 건너뛴 대기 글:"] + [f"- {s}" for s in result.skipped]
        if result.report:
            lines += ["", "```", result.report, "```"]
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="온팜 이야기 대기 글 한 편 게시")
    ap.add_argument("--root", default=None, help="저장소 폴더(기본: 이 스크립트가 든 저장소)")
    ap.add_argument("--banned", default=None, help="금지 표현 목록 파일(기본: scripts/qa/journal_banned.json)")
    ap.add_argument("--today", default=None, help="게시 날짜를 직접 정한다(시험용). 예: 2026-12-15")
    ap.add_argument("--dry-run", action="store_true", help="옮기지 않고 무엇이 올라갈지만 보여 준다")
    args = ap.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass

    root = Path(args.root).resolve() if args.root else REPO_ROOT
    date = args.today or today_kst()
    if not lint._valid_date(date):
        print(f"게시를 시작하지 못했습니다: 날짜가 맞지 않습니다({date}). 2026-12-15 같은 꼴로 적습니다.", file=sys.stderr)
        return 2
    try:
        rules = lint.load_rules(Path(args.banned) if args.banned else None)
    except lint.ConfigError as e:
        print(f"게시를 시작하지 못했습니다: {e}", file=sys.stderr)
        return 2

    result = publish(root, rules, date, args.dry_run)

    for s in result.skipped:
        print(f"건너뜀(draft: true): {s}")
    print(result.message)
    if result.status in ("published", "would-publish"):
        print(f"  제목: {result.title}")
        print(f"  주소: /journal/{result.slug}/")
        print(f"  게시 날짜: {result.date}")
        print(f"  남은 대기 글: {result.remaining}편")
    if result.report:
        print()
        print(result.report)
        if os.environ.get("GITHUB_ACTIONS") == "true" and result.source:
            print(f"::error file={result.source}::{result.message}")
    write_github_files(result, args.dry_run)
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
