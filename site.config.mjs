/* 누리집 설정. 글 창고(온팜 이야기)의 이름, 소개 문구, 검색 등록 값은 이 파일 한 곳에서 바꾼다.
   화면(app/journal), 첫 화면 푸터(app/page.tsx), 사이트맵, RSS 가 모두 이 값을 읽는다.

   문구를 고칠 때 지킬 것: 줄표와 화살표를 쓰지 않는다. 면허 이름, 회사 이름, 값은 적지 않는다. */

export const site = {
  /** 맨 끝에 빗금(/)을 붙이지 않는다. */
  url: 'https://onpharm.kr',
  name: '온팜',
  language: 'ko-KR',
  locale: 'ko_KR',
  /** app/layout.tsx 의 구조화 데이터에 있는 기관 식별 주소와 같은 값 */
  organizationId: 'https://onpharm.kr/#org',
  logo: 'https://onpharm.kr/logo.png',
  /** 글에 cover 가 없을 때 공유 미리보기에 쓰는 그림 */
  shareImage: { url: 'https://onpharm.kr/og-image.jpg', width: 1200, height: 630 },
  /** 사이트맵에 적는 기존 화면. 화면을 크게 고친 날에만 lastModified 를 바꾼다. */
  pages: [
    { path: '/', lastModified: '2026-10-23', changeFrequency: 'weekly', priority: 1 },
    { path: '/partner/', lastModified: '2026-10-23', changeFrequency: 'monthly', priority: 0.5 }
  ]
};

export const journal = {
  /** 메뉴 이름. 머리 링크, 첫 화면 푸터, 목록 제목, RSS 제목에 쓰인다. */
  name: '온팜 이야기',
  path: '/journal/',
  feedPath: '/journal/rss.xml',
  /** 목록 화면 제목 아래 한 줄 */
  intro: '원료 이야기부터 동네 약국에서 만나는 방법까지, 온팜의 소식을 한 편씩 전합니다.',
  /** 검색 결과와 RSS 에 나가는 설명 */
  description: '원료 이야기부터 동네 약국에서 만나는 방법까지, 온팜의 소식을 한 편씩 전하는 글 모음입니다.',
  emptyTitle: '첫 글을 준비하고 있습니다',
  emptyText: '글이 올라오면 이 자리에 차례로 쌓입니다.',
  sourcesTitle: '출처',
  homeButton: '온팜 첫 화면으로',
  draftNotice: '이 글은 초안입니다. 운영 누리집에는 나오지 않습니다.',
  draftLabel: '초안'
};

/* 검색 등록(소유 확인) 값. 비워 두면 태그가 나가지 않는다.
   네이버 서치어드바이저와 구글 서치콘솔이 주는 메타 태그의 content 값만 따옴표 안에 넣는다.
   태그 한 줄을 통째로 붙여 넣어도 content 값만 골라 쓴다. 비밀값이 아니라 저장소에 올려도 된다. */
export const verification = {
  naver: '',
  google: ''
};
