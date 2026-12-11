import { countVisiblePosts } from './app/lib/journal/posts.mjs';

/** @type {import('next').NextConfig} */
const isProd = process.env.NODE_ENV === 'production';
// GitHub Pages serves under /<repo>/. Override REPO to match the actual GitHub repo name.
const repo = process.env.GH_PAGES_REPO || 'onpharm-lp';

const nextConfig = {
  output: 'export',
  reactStrictMode: true,
  trailingSlash: true,
  basePath: '',
  assetPrefix: '',
  /* 글 창고(온팜 이야기)에 보이는 글 수. 첫 화면 바닥글이 이 값이 1 이상일 때만 글 창고 줄을 낸다.
     원고가 형식에 맞지 않으면 여기서 오류가 나 빌드가 멈춘다(깨진 글이 빠진 채 배포되지 않게). */
  env: {
    NEXT_PUBLIC_JOURNAL_POST_COUNT: String(countVisiblePosts())
  },
  images: {
    unoptimized: true,
    remotePatterns: [
      { protocol: 'https', hostname: 'images.unsplash.com' }
    ]
  }
};

export default nextConfig;
