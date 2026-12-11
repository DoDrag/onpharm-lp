/* 글 창고 원고 읽기. content/journal/*.md 를 읽어 화면, 사이트맵, RSS, 첫 화면 푸터에 넘긴다.

   순수 ESM(.mjs)으로 둔 까닭: next.config.mjs 도 이 파일을 불러 "보이는 글이 몇 편인지" 를 센다
   (첫 화면 푸터의 글 창고 링크를 글이 한 편 이상일 때만 보이게 하려고).

   ★ 원고가 형식에 맞지 않으면 여기서 오류를 던져 빌드를 멈춘다. 깨진 글이 조용히 빠진 채 배포되지 않게 한다.
     금지 표현 점검은 여기서 하지 않는다. 그 일은 scripts/qa/journal_lint.py 가 맡는다.

   초안(draft: true)은 운영 빌드에서 빠진다. 로컬에서 볼 때만 환경 변수 JOURNAL_SHOW_DRAFTS=1 을 준다. */

import fs from 'node:fs';
import path from 'node:path';
import { parseDocument } from './frontmatter.mjs';

export const SLUG_RE = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;
export const SLUG_MAX = 80;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;
const URL_RE = /^https?:\/\/[^\s<>"']+$/;
const COVER_URL_RE = /^https:\/\/[^\s<>"']+$/;
const ALLOWED_KEYS = ['title', 'description', 'slug', 'date', 'keywords', 'sources', 'cover', 'draft', 'allow'];

/**
 * @typedef {{ name: string, url: string }} JournalSource
 * @typedef {{
 *   slug: string, title: string, description: string, date: string,
 *   keywords: string[], sources: JournalSource[], cover: string,
 *   draft: boolean, body: string, file: string
 * }} JournalPost
 */

export function journalDir(root = process.cwd()) {
  return path.join(root, 'content', 'journal');
}

/** 초안을 보여 주는 빌드인가(로컬 확인용). */
export function showDrafts() {
  return process.env.JOURNAL_SHOW_DRAFTS === '1';
}

/** 2026-02-30 같은 없는 날짜를 거른다. */
export function isRealDate(value) {
  if (typeof value !== 'string' || !DATE_RE.test(value)) return false;
  const [y, m, d] = value.split('-').map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.getUTCFullYear() === y && dt.getUTCMonth() === m - 1 && dt.getUTCDate() === d;
}

/**
 * 머리말 값을 확인해 글 한 편으로 만든다. 맞지 않으면 까닭을 모아 오류를 던진다.
 * @param {Record<string, any>} meta
 * @param {string} body
 * @param {string} file
 * @returns {JournalPost}
 */
export function toPost(meta, body, file) {
  /** @type {string[]} */
  const bad = [];
  const str = (v) => (typeof v === 'string' ? v.trim() : '');

  for (const key of Object.keys(meta)) {
    if (!ALLOWED_KEYS.includes(key)) bad.push(`모르는 칸 '${key}'`);
  }
  const title = str(meta.title);
  const description = str(meta.description);
  if (!title) bad.push('title 이 비어 있음');
  if (!description) bad.push('description 이 비어 있음');

  const slug = typeof meta.slug === 'string' ? meta.slug : '';
  if (!SLUG_RE.test(slug) || slug.length > SLUG_MAX) bad.push('slug 는 영문 소문자, 숫자, 하이픈으로만 적음');

  let draft = false;
  if (meta.draft === true || meta.draft === false) draft = meta.draft;
  else if (meta.draft !== undefined && meta.draft !== '') bad.push('draft 는 true 또는 false');

  const date = typeof meta.date === 'string' ? meta.date : '';
  if (!isRealDate(date)) bad.push('date 는 2026-12-15 같은 꼴의 실제 날짜');

  /** @type {string[]} */
  let keywords = [];
  if (Array.isArray(meta.keywords) && meta.keywords.every((x) => typeof x === 'string' && x.trim())) {
    keywords = meta.keywords.map((x) => x.trim());
  } else if (meta.keywords !== undefined && meta.keywords !== '') {
    bad.push('keywords 는 목록');
  }

  /** @type {JournalSource[]} */
  const sources = [];
  if (!Array.isArray(meta.sources) || meta.sources.length === 0) {
    bad.push('sources(출처)가 없음');
  } else {
    meta.sources.forEach((s, i) => {
      const name = s && typeof s === 'object' ? str(s.name) : '';
      const url = s && typeof s === 'object' && typeof s.url === 'string' ? s.url : '';
      if (!name || !URL_RE.test(url)) bad.push(`출처 ${i + 1}번의 name 또는 url 이 맞지 않음`);
      else sources.push({ name, url });
    });
  }

  let cover = '';
  if (typeof meta.cover === 'string' && meta.cover) {
    const local = meta.cover.startsWith('/') && !meta.cover.startsWith('//') && !meta.cover.includes('..');
    if (local || COVER_URL_RE.test(meta.cover)) cover = meta.cover;
    else bad.push('cover 는 /journal/그림.jpg 같은 public 안 주소나 https 주소');
  } else if (meta.cover !== undefined && meta.cover !== '') {
    bad.push('cover 는 그림 주소 하나');
  }

  if (!body.trim()) bad.push('본문이 비어 있음');

  if (bad.length) {
    throw new Error(`[온팜 이야기] ${file}: ${bad.join(' / ')}. 고친 뒤 scripts/qa/journal_lint.py 로 점검해 주세요.`);
  }
  return { slug, title, description, date, keywords, sources, cover, draft, body, file };
}

/**
 * content/journal 의 글을 전부 읽는다(초안 포함). 새 글이 앞에 온다.
 * @param {string} [dir]
 * @returns {JournalPost[]}
 */
export function readAllPosts(dir = journalDir()) {
  if (!fs.existsSync(dir)) return [];
  const files = fs.readdirSync(dir).filter((f) => f.toLowerCase().endsWith('.md')).sort();
  /** @type {JournalPost[]} */
  const posts = [];
  /** @type {Map<string, string>} */
  const seen = new Map();
  for (const file of files) {
    const text = fs.readFileSync(path.join(dir, file), 'utf8');
    let doc;
    try {
      doc = parseDocument(text);
    } catch (err) {
      const why = err instanceof Error ? err.message : String(err);
      throw new Error(`[온팜 이야기] ${file}: 머리말을 읽지 못했습니다. ${why}`);
    }
    const post = toPost(doc.meta, doc.body, file);
    const other = seen.get(post.slug);
    if (other) throw new Error(`[온팜 이야기] slug '${post.slug}' 가 겹칩니다: ${other}, ${file}`);
    seen.set(post.slug, file);
    posts.push(post);
  }
  posts.sort((a, b) => (a.date === b.date ? (a.file < b.file ? 1 : -1) : a.date < b.date ? 1 : -1));
  return posts;
}

/** 게시된 글(초안 제외). 사이트맵과 RSS 는 늘 이것만 쓴다. */
export function getPublishedPosts(dir) {
  return readAllPosts(dir).filter((p) => !p.draft);
}

/** 화면에 보일 글. 운영 빌드에서는 게시된 글만, JOURNAL_SHOW_DRAFTS=1 이면 초안까지. */
export function getVisiblePosts(dir) {
  return showDrafts() ? readAllPosts(dir) : getPublishedPosts(dir);
}

export function countVisiblePosts(dir) {
  return getVisiblePosts(dir).length;
}

/** 2026-12-15 을 '2026년 12월 15일' 로. */
export function formatDateKo(date) {
  const [y, m, d] = date.split('-').map(Number);
  return `${y}년 ${m}월 ${d}일`;
}

/** 게시 날짜의 한국 시각 0시(ISO 8601). */
export function isoDateKst(date) {
  return `${date}T00:00:00+09:00`;
}

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** RSS 가 쓰는 날짜 꼴(RFC 822). 한국 시각 0시 기준이라 빌드한 때와 상관없이 같은 값이 나온다. */
export function rfc822DateKst(date) {
  const [y, m, d] = date.split('-').map(Number);
  const day = new Date(Date.UTC(y, m - 1, d)).getUTCDay();
  return `${DAYS[day]}, ${String(d).padStart(2, '0')} ${MONTHS[m - 1]} ${y} 00:00:00 +0900`;
}
