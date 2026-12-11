'use client';

/* =============================================================================
   onpharm.kr 메인 — 소비자 면(면 A) 하나뿐이다.

   ── 이번 라운드의 구조 변경: 면 B 를 `/partner/` 로 분리 ──────────────────
   예전에는 이 페이지에 면 A·B 를 같이 두고 hidden 으로 갈랐다. 게이트를 걸어도
   면 B 마크업이 이 페이지의 HTML 과 JS 번들에 그대로 실려 소스 보기로 읽혔다.
   지금은 **이 페이지에 면 B 가 한 글자도 없다.** 게이트·면 B·noscript 폴백은
   전부 app/partner/ 로 갔다.

   ── 진입점 ────────────────────────────────────────────────────────────────
   헤더 우측 작은 텍스트 링크 + 페이지 최하단 한 줄, 둘뿐이다. 둘 다 평범한
   <a href="/partner/"> 라 JS 가 꺼져도 눌린다. 탭 2개 병렬 구조는 두지 않는다 —
   "A 냐 B 냐 고르세요" 라는 동급 선택 신호가 소비자의 호기심 클릭을 유발한다.

   ── 구 링크 호환 ──────────────────────────────────────────────────────────
   예전 주소 `/#partner`, `/#b06_apply` 가 어딘가 공유돼 있을 수 있다.
   들어오면 `/partner/` 로 넘긴다(#b06_apply 는 앵커를 유지한 채).

   ★ 면의 콘텐츠는 전부 app/generated/ 에서 온다. 여기서 면 문구를 고치지 마라.
     생성기 copy_a.json -> onpharm_build.py -> export_nextjs.py
     셸(헤더/푸터) 문구만 이 파일에 있다.
   ============================================================================= */

import { useEffect } from 'react';
import { OnPharmFace } from './components/OnPharmFace';
import { BrandLogo } from './components/BrandLogo';
/* 면 A 만 import 한다. 면 B 는 별도 모듈(faceB.ts)이라 이 페이지 청크에 실리지 않는다.
   두 면을 한 모듈(faces.ts)에서 꺼내면 webpack 이 모듈 통째를 공유 청크로 빼서
   고객 페이지 번들에 면 B 가 따라온다 — 그게 분리 이전의 실제 누수였다. */
import { FACE_A_HTML } from './generated/faceA';
import { APPLY_HASH, PARTNER_PATH } from './lib/gate';
import { journal } from '../site.config.mjs';

/** 예전 한 페이지 구조에서 면 B 를 열던 해시. 지금은 리다이렉트 대상일 뿐이다. */
const LEGACY_PARTNER_HASH = '#partner';

/* 셸 문구 — 화면에 나가는 전량.
   금칙 준수: 면허 명칭 미사용(금칙 2 / 린터 R2·R9), 협회·회사 실명 없음, 금액 없음. */
const TXT = {
  skip: '본문 바로가기',
  headerLink: '약국 파트너 안내',
  footQuestion: '약국 운영자이신가요?',
  footLink: '파트너 안내 보기',
  instaLabel: '온팜 인스타그램 (새 창)'
} as const;

/** 글 창고(온팜 이야기)에 보이는 글 수. next.config.mjs 가 빌드할 때 세어 넣는다.
    한 편 이상일 때만 바닥글에 글 창고 줄이 나온다. 이름과 주소는 site.config.mjs 에서 바꾼다. */
const JOURNAL_POST_COUNT = Number(process.env.NEXT_PUBLIC_JOURNAL_POST_COUNT || '0');

/** 온팜 공식 인스타그램(2026-11-11 대표 지시로 바닥글에 연결). 아이콘은 흰 선 한 가지 색 - 인스타 고유색은 쓰지 않는다(BI 단일 강조색). */
const INSTAGRAM_URL = 'https://www.instagram.com/onpharm_official/';

export default function HomePage() {
  /* 구 링크 호환. replace 라 뒤로가기에 `/#partner` 가 남지 않는다. */
  useEffect(() => {
    const go = () => {
      const hash = (window.location.hash || '').toLowerCase();
      if (hash === LEGACY_PARTNER_HASH) {
        window.location.replace(PARTNER_PATH);
      } else if (hash === APPLY_HASH) {
        window.location.replace(PARTNER_PATH + APPLY_HASH);
      }
    };
    go();
    window.addEventListener('hashchange', go);
    return () => window.removeEventListener('hashchange', go);
  }, []);

  return (
    <>
      <a className="op-skip" href="#op-face-a">
        {TXT.skip}
      </a>
      <header className="op-shell-bar">
        <div className="op-shell-bar__inner">
          {/* 로고는 여기(흰 단색 면) 하나. 히어로 사진 위에는 두지 않는다 — BI p10 사용금지. */}
          <a className="op-shell-logo" href="/" aria-label="온팜약국 홈">
            <BrandLogo />
          </a>
          {/* 오렌지를 쓰지 않는다 — 오렌지는 소비자 CTA 전용이다. */}
          <a className="op-shell-link" href={PARTNER_PATH}>
            {TXT.headerLink} <span aria-hidden="true">→</span>
          </a>
        </div>
      </header>

      <main>
        <div className="op-shell-panel" id="op-face-a">
          <OnPharmFace html={FACE_A_HTML} active />
        </div>
      </main>

      {/* 주 진입점. 소비자에게는 자기선택적으로 무시되고, 약국에게는 눈에 띈다.
          생성기 면의 footer 는 embed 추출 대상이 아니라 사이트에는 오지 않는다. 셸이 직접 그린다. */}
      <footer className="op-shell-foot">
        <div className="op-shell-foot__inner">
          {/* (2026-11-02 디자인 맵) 메디코치 맨 아래 차콜 바닥글: 흰 로고(BI 어두운 면 = 흰색) + 파트너 한 줄 */}
          <span className="op-shell-foot__logo" role="img" aria-label="온팜">
            <BrandLogo />
          </span>
          <div className="op-shell-foot__right">
            {JOURNAL_POST_COUNT > 0 ? (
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
    </>
  );
}
