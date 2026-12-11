import type { ReactNode } from 'react';
import { BrandLogo } from '../components/BrandLogo';
import { countVisiblePosts } from '../lib/journal/posts.mjs';
import { journal } from '../../site.config.mjs';
import './journal.css';

/* =============================================================================
   글 창고(온팜 이야기)의 틀. 머리 바와 바닥글은 첫 화면(app/page.tsx)의 셸과 같은 마크업,
   같은 클래스(.op-shell-*)를 쓴다. 그래서 같은 사이트로 보인다.

   첫 화면의 셸은 클라이언트 컴포넌트 안에 있어 그대로 가져다 쓸 수 없다. 여기에 같은 꼴로 한 번 더 적었다.
   첫 화면 바닥글의 문구나 링크를 고치면 이 파일도 같이 고친다.

   문구 규칙은 첫 화면 셸과 같다: 면허 이름, 회사 이름, 값은 적지 않는다. 줄표와 화살표도 쓰지 않는다.
   ============================================================================= */

const TXT = {
  skip: '본문 바로가기',
  homeLabel: '온팜약국 홈',
  footQuestion: '약국 운영자이신가요?',
  footLink: '파트너 안내 보기',
  instaLabel: '온팜 인스타그램 (새 창)'
} as const;

const PARTNER_PATH = '/partner/';
const INSTAGRAM_URL = 'https://www.instagram.com/onpharm_official/';

export default function JournalLayout({ children }: { children: ReactNode }) {
  /* 첫 화면 바닥글과 같은 규칙: 보이는 글이 한 편 이상일 때만 글 창고 줄을 낸다. */
  const hasPosts = countVisiblePosts() > 0;
  return (
    <>
      <a className="op-skip" href="#opj-main">
        {TXT.skip}
      </a>
      {/* 글이 짧아도 바닥글이 화면 맨 아래에 놓이게 세로로 쌓는 칸 */}
      <div className="opj-page">
        <header className="op-shell-bar">
          <div className="op-shell-bar__inner">
            <a className="op-shell-logo" href="/" aria-label={TXT.homeLabel}>
              <BrandLogo />
            </a>
            <a className="op-shell-link" href={journal.path}>
              {journal.name}
            </a>
          </div>
        </header>

        <main id="opj-main" className="opj">
          {children}
        </main>

        <footer className="op-shell-foot">
          <div className="op-shell-foot__inner">
            <span className="op-shell-foot__logo" role="img" aria-label="온팜">
              <BrandLogo />
            </span>
            <div className="op-shell-foot__right">
              {hasPosts ? (
                <p className="op-shell-foot__line">
                  <a className="op-shell-foot__link" href={journal.path}>
                    {journal.name}
                  </a>
                </p>
              ) : null}
              <p className="op-shell-foot__line">
                <span className="op-shell-foot__q">{TXT.footQuestion}</span>
                <a className="op-shell-foot__link" href={PARTNER_PATH}>
                  {TXT.footLink}
                </a>
              </p>
              <a
                className="op-shell-foot__sns"
                href={INSTAGRAM_URL}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={TXT.instaLabel}
              >
                <svg
                  viewBox="0 0 24 24"
                  width="22"
                  height="22"
                  aria-hidden="true"
                  focusable="false"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <rect x="3.5" y="3.5" width="17" height="17" rx="5" />
                  <circle cx="12" cy="12" r="4" />
                  <circle cx="17.2" cy="6.8" r="0.9" fill="currentColor" stroke="none" />
                </svg>
              </a>
            </div>
          </div>
        </footer>
      </div>
    </>
  );
}
