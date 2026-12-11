/* 원고 본문(마크다운)을 HTML 로 바꾼다. 빌드할 때만 돌고 방문자 브라우저에는 실리지 않는다.

   지키는 것
   - 원고에 적힌 HTML 은 태그로 쓰지 않고 글자 그대로 보여 준다(점검 스크립트도 본문의 HTML 을 막는다. 이중 잠금).
   - 링크와 그림 주소는 https, http, mailto, 사이트 안 주소(/...), 글 안 이동(#...)만 받는다. 그 밖의 주소는 글자만 남긴다.
   - 바깥 사이트 링크는 새 창으로 열고 rel="noopener noreferrer" 를 붙인다.
   - 본문의 제목은 h2 부터다(h1 은 글 제목 하나). 원고에 # 가 있어도 h2 로 내린다. */

import { Marked, type Tokens } from 'marked';
import { site } from '../../../site.config.mjs';

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

const SAFE_LINK = /^(https?:\/\/|mailto:|\/(?!\/)|#)/i;
const SAFE_IMAGE = /^(https:\/\/|\/(?!\/))/i;

function cleanUrl(href: string, allow: RegExp): string | null {
  const raw = (href || '').trim();
  if (!allow.test(raw)) return null;
  try {
    return encodeURI(raw).replace(/%25/g, '%');
  } catch {
    return null;
  }
}

function isExternal(href: string): boolean {
  if (!/^https?:\/\//i.test(href)) return false;
  return !(href === site.url || href.startsWith(`${site.url}/`));
}

const marked = new Marked({ gfm: true, breaks: false, async: false });

marked.use({
  renderer: {
    html(token: Tokens.HTML | Tokens.Tag): string {
      return escapeHtml(token.text);
    },
    heading(token: Tokens.Heading): string {
      const level = Math.min(Math.max(token.depth, 2), 4);
      return `<h${level}>${this.parser.parseInline(token.tokens)}</h${level}>\n`;
    },
    link(token: Tokens.Link): string {
      const inner = this.parser.parseInline(token.tokens);
      const href = cleanUrl(token.href, SAFE_LINK);
      if (href === null) return inner;
      let out = `<a href="${escapeHtml(href)}"`;
      if (token.title) out += ` title="${escapeHtml(token.title)}"`;
      if (isExternal(href)) out += ' target="_blank" rel="noopener noreferrer"';
      return `${out}>${inner}</a>`;
    },
    image(token: Tokens.Image): string {
      const alt = escapeHtml(token.text || '');
      const src = cleanUrl(token.href, SAFE_IMAGE);
      if (src === null) return alt;
      let out = `<img src="${escapeHtml(src)}" alt="${alt}" loading="lazy" decoding="async"`;
      if (token.title) out += ` title="${escapeHtml(token.title)}"`;
      return `${out}>`;
    }
  }
});

/** 본문 마크다운을 HTML 문자열로. 표는 좁은 화면에서 옆으로 밀 수 있게 한 겹 감싼다. */
export function renderMarkdown(markdown: string): string {
  const html = marked.parse(markdown) as string;
  return html.replace(/<table>/g, '<div class="opj-table"><table>').replace(/<\/table>/g, '</table></div>');
}

/** <script type="application/ld+json"> 안에 넣을 문자열. 닫는 태그나 주석 시작으로 읽힐 글자를 바꿔 둔다. */
export function jsonLd(data: unknown): string {
  return JSON.stringify(data)
    .replace(/</g, '\\u003c')
    .replace(/>/g, '\\u003e')
    .replace(/&/g, '\\u0026')
    .replace(/\u2028/g, '\\u2028')
    .replace(/\u2029/g, '\\u2029');
}
