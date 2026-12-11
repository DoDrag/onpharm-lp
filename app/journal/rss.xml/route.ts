import { getPublishedPosts, rfc822DateKst } from '../../lib/journal/posts.mjs';
import { journal, site } from '../../../site.config.mjs';

/* RSS 2.0 (/journal/rss.xml). 빌드할 때 파일 하나로 구워진다.
   게시된 글만 싣는다(초안은 어떤 빌드에서도 빠진다). 글이 없으면 항목이 없는 채널만 나간다.
   날짜는 글의 게시 날짜에서만 만든다. 빌드한 시각을 넣지 않아 같은 원고면 늘 같은 파일이 나온다. */

export const dynamic = 'force-static';

function xml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

export function GET(): Response {
  const posts = getPublishedPosts();
  const listUrl = `${site.url}${journal.path}`;
  const feedUrl = `${site.url}${journal.feedPath}`;

  const items = posts
    .map((post) => {
      const url = `${listUrl}${post.slug}/`;
      return [
        '    <item>',
        `      <title>${xml(post.title)}</title>`,
        `      <link>${xml(url)}</link>`,
        `      <guid isPermaLink="true">${xml(url)}</guid>`,
        `      <pubDate>${rfc822DateKst(post.date)}</pubDate>`,
        `      <description>${xml(post.description)}</description>`,
        '    </item>'
      ].join('\n');
    })
    .join('\n');

  const lines = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
    '  <channel>',
    `    <title>${xml(`${journal.name} | ${site.name}`)}</title>`,
    `    <link>${xml(listUrl)}</link>`,
    `    <description>${xml(journal.description)}</description>`,
    '    <language>ko</language>',
    `    <atom:link href="${xml(feedUrl)}" rel="self" type="application/rss+xml" />`
  ];
  if (posts.length > 0) lines.push(`    <lastBuildDate>${rfc822DateKst(posts[0].date)}</lastBuildDate>`);
  if (items) lines.push(items);
  lines.push('  </channel>', '</rss>', '');

  return new Response(lines.join('\n'), {
    headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' }
  });
}
