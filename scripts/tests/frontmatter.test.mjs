/* 사이트 쪽 원고 읽기(app/lib/journal) 시험.
   돌리는 법(저장소 폴더에서): node --test scripts/tests/frontmatter.test.mjs

   머리말 읽기는 점검 스크립트(파이썬)와 같은 시험 파일(frontmatter_cases.json)을 쓴다.
   두 쪽이 같은 원고를 다르게 읽으면 점검이 뜻이 없기 때문이다. */

import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { FrontmatterError, parseDocument } from '../../app/lib/journal/frontmatter.mjs';
import {
  formatDateKo,
  getPublishedPosts,
  isRealDate,
  readAllPosts,
  rfc822DateKst,
  toPost
} from '../../app/lib/journal/posts.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const { cases } = JSON.parse(fs.readFileSync(path.join(here, 'frontmatter_cases.json'), 'utf8'));

test('머리말 읽기가 점검 스크립트와 같은 결과를 낸다', () => {
  assert.ok(cases.length > 10);
  for (const c of cases) {
    if (c.error) {
      assert.throws(() => parseDocument(c.text), FrontmatterError, c.name);
    } else {
      const doc = parseDocument(c.text);
      assert.deepEqual(doc.meta, c.meta, c.name);
      assert.equal(doc.body, c.body, c.name);
    }
  }
});

const good = {
  title: '제목',
  description: '설명',
  slug: 'good-post',
  date: '2026-12-15',
  sources: [{ name: '자료', url: 'https://example.com/' }]
};

test('형식이 맞는 글은 받아들이고, 맞지 않는 글은 빌드를 멈춘다', () => {
  const post = toPost(good, '본문', 'a.md');
  assert.equal(post.slug, 'good-post');
  assert.equal(post.draft, false);
  assert.deepEqual(post.keywords, []);
  for (const bad of [
    { ...good, title: '' },
    { ...good, description: '' },
    { ...good, slug: 'Bad_Slug' },
    { ...good, date: '2026-02-30' },
    { ...good, date: '' },
    { ...good, sources: [] },
    { ...good, sources: [{ name: '자료', url: 'javascript:alert(1)' }] },
    { ...good, cover: 'javascript:alert(1)' },
    { ...good, draft: 'yes' },
    { ...good, author: '누군가' }
  ]) {
    assert.throws(() => toPost(bad, '본문', 'a.md'), /온팜 이야기/);
  }
  assert.throws(() => toPost(good, '   ', 'a.md'), /본문/);
});

test('날짜 꼴', () => {
  assert.equal(isRealDate('2026-12-15'), true);
  assert.equal(isRealDate('2026-02-30'), false);
  assert.equal(formatDateKo('2026-12-05'), '2026년 12월 5일');
  assert.equal(rfc822DateKst('2026-12-15'), 'Tue, 15 Dec 2026 00:00:00 +0900');
});

test('초안은 게시된 글에서 빠지고, 새 글이 앞에 오며, 겹치는 slug 는 빌드를 멈춘다', () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'opj-'));
  try {
    const write = (name, slug, date, extra = '') =>
      fs.writeFileSync(
        path.join(dir, name),
        `---\ntitle: 글 ${slug}\ndescription: 설명\nslug: ${slug}\ndate: ${date}\nsources:\n  - name: 자료\n    url: https://example.com/\n${extra}---\n본문\n`
      );
    write('2026-12-15-a.md', 'a', '2026-12-15');
    write('2026-12-18-b.md', 'b', '2026-12-18');
    write('sample.md', 'sample', '2026-12-20', 'draft: true\n');
    assert.deepEqual(readAllPosts(dir).map((p) => p.slug), ['sample', 'b', 'a']);
    assert.deepEqual(getPublishedPosts(dir).map((p) => p.slug), ['b', 'a']);
    write('2026-12-19-a-again.md', 'a', '2026-12-19');
    assert.throws(() => readAllPosts(dir), /겹칩니다/);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
