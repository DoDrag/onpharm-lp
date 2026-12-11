import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import { formatDateKo, getVisiblePosts, isoDateKst } from '../../lib/journal/posts.mjs';
import { jsonLd, renderMarkdown } from '../../lib/journal/render';
import { journal, site } from '../../../site.config.mjs';

/* =============================================================================
   글 창고 화면. 목록(/journal/)과 본문(/journal/<slug>/)을 이 파일 하나가 그린다.

   왜 한 파일인가: 정적 export 는 [slug] 꼴 화면에 만들 주소가 하나도 없으면 빌드가 멈춘다.
   게시된 글이 0편인 날에도 빌드가 돌아야 하므로, 목록 주소가 늘 하나 들어가는
   [[...slug]] 꼴로 두 화면을 같이 만든다.

   전부 빌드할 때 HTML 로 구워진다. 방문자 브라우저에서 도는 코드는 없다.
   ============================================================================= */

type Params = { slug?: string[] };

export const dynamicParams = false;

export function generateStaticParams(): Params[] {
  return [{ slug: [] }, ...getVisiblePosts().map((post) => ({ slug: [post.slug] }))];
}

function findPost(params: Params) {
  const parts = params.slug ?? [];
  if (parts.length !== 1) return null;
  return getVisiblePosts().find((post) => post.slug === parts[0]) ?? null;
}

function postUrl(slug: string): string {
  return `${site.url}${journal.path}${slug}/`;
}

function absoluteUrl(pathOrUrl: string): string {
  return pathOrUrl.startsWith('/') ? `${site.url}${pathOrUrl}` : pathOrUrl;
}

const FEED_LINK = {
  'application/rss+xml': [{ url: journal.feedPath, title: journal.name }]
};

export function generateMetadata({ params }: { params: Params }): Metadata {
  const parts = params.slug ?? [];

  if (parts.length === 0) {
    const title = `${journal.name} | ${site.name}`;
    const hasPosts = getVisiblePosts().length > 0;
    return {
      title,
      description: journal.description,
      alternates: { canonical: journal.path, types: FEED_LINK },
      /* 글이 한 편도 없는 동안에는 검색에 올리지 않는다(빈 화면이 먼저 잡히지 않게). */
      ...(hasPosts ? {} : { robots: { index: false, follow: true } }),
      openGraph: {
        type: 'website',
        locale: site.locale,
        url: `${site.url}${journal.path}`,
        siteName: site.name,
        title,
        description: journal.description,
        images: [{ ...site.shareImage, alt: journal.name }]
      },
      twitter: {
        card: 'summary_large_image',
        title,
        description: journal.description,
        images: [site.shareImage.url]
      }
    };
  }

  const post = findPost(params);
  if (!post) return {};
  const title = `${post.title} | ${journal.name}`;
  const image = post.cover ? { url: absoluteUrl(post.cover), alt: post.title } : { ...site.shareImage, alt: post.title };
  return {
    title,
    description: post.description,
    ...(post.keywords.length ? { keywords: post.keywords } : {}),
    alternates: { canonical: `${journal.path}${post.slug}/`, types: FEED_LINK },
    /* 초안은 로컬에서 볼 때만 화면이 생긴다. 그때도 검색에는 올리지 않는다. */
    ...(post.draft ? { robots: { index: false, follow: false } } : {}),
    openGraph: {
      type: 'article',
      locale: site.locale,
      url: postUrl(post.slug),
      siteName: site.name,
      title: post.title,
      description: post.description,
      publishedTime: isoDateKst(post.date),
      modifiedTime: isoDateKst(post.date),
      images: [image]
    },
    twitter: {
      card: 'summary_large_image',
      title: post.title,
      description: post.description,
      images: [image.url]
    }
  };
}

function HomeBand() {
  return (
    <section className="opj-close">
      <div className="opj-inner">
        <a className="op-btn opj-close__btn" href="/">
          {journal.homeButton}
        </a>
      </div>
    </section>
  );
}

function ListPage() {
  const posts = getVisiblePosts();
  return (
    <>
      <section className="opj-head">
        <div className="opj-inner">
          <h1 className="opj-head__title">{journal.name}</h1>
          <p className="opj-head__lead">{journal.intro}</p>
        </div>
      </section>

      <section className="opj-list-sec">
        <div className="opj-inner opj-inner--narrow">
          {posts.length === 0 ? (
            <div className="opj-empty">
              <p className="opj-empty__title">{journal.emptyTitle}</p>
              <p className="opj-empty__text">{journal.emptyText}</p>
            </div>
          ) : (
            <ul className="opj-list">
              {posts.map((post) => (
                <li key={post.slug} className="opj-item">
                  <a className="opj-item__link" href={`${journal.path}${post.slug}/`}>
                    <div className="opj-item__text">
                      <p className="opj-item__meta">
                        <time dateTime={post.date}>{formatDateKo(post.date)}</time>
                        {post.draft ? <span className="opj-tag">{journal.draftLabel}</span> : null}
                      </p>
                      <h2 className="opj-item__title">{post.title}</h2>
                      <p className="opj-item__desc">{post.description}</p>
                    </div>
                    {post.cover ? (
                      <img className="opj-item__cover" src={post.cover} alt="" loading="lazy" decoding="async" />
                    ) : null}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <HomeBand />
    </>
  );
}

function PostPage({ post }: { post: NonNullable<ReturnType<typeof findPost>> }) {
  const url = postUrl(post.slug);
  const image = post.cover ? absoluteUrl(post.cover) : site.shareImage.url;
  const data = {
    '@context': 'https://schema.org',
    '@type': 'Article',
    headline: post.title,
    description: post.description,
    inLanguage: site.language,
    datePublished: isoDateKst(post.date),
    dateModified: isoDateKst(post.date),
    url,
    mainEntityOfPage: { '@type': 'WebPage', '@id': url },
    image: [image],
    author: { '@type': 'Organization', '@id': site.organizationId, name: site.name, url: `${site.url}/` },
    publisher: {
      '@type': 'Organization',
      '@id': site.organizationId,
      name: site.name,
      logo: { '@type': 'ImageObject', url: site.logo }
    },
    ...(post.keywords.length ? { keywords: post.keywords.join(', ') } : {}),
    citation: post.sources.map((source) => ({ '@type': 'CreativeWork', name: source.name, url: source.url }))
  };

  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(data) }} />
      <article className="opj-post">
        <div className="opj-inner opj-inner--narrow">
          {post.draft ? <p className="opj-note">{journal.draftNotice}</p> : null}
          <header className="opj-post__head">
            <p className="opj-eyebrow">
              <a href={journal.path}>{journal.name}</a>
            </p>
            <h1 className="opj-post__title">{post.title}</h1>
            <p className="opj-post__date">
              <time dateTime={post.date}>{formatDateKo(post.date)}</time>
            </p>
          </header>

          {post.cover ? <img className="opj-post__cover" src={post.cover} alt="" decoding="async" /> : null}

          {/* 본문은 원고(마크다운)를 빌드할 때 HTML 로 바꾼 것이다. 원고의 HTML 태그는 글자로만 나간다(render.ts). */}
          <div className="opj-body" dangerouslySetInnerHTML={{ __html: renderMarkdown(post.body) }} />

          <section className="opj-sources" aria-labelledby="opj-sources-title">
            <h2 className="opj-sources__title" id="opj-sources-title">
              {journal.sourcesTitle}
            </h2>
            <ol className="opj-sources__list">
              {post.sources.map((source, index) => (
                <li key={index}>
                  <a href={source.url} target="_blank" rel="noopener noreferrer">
                    {source.name}
                  </a>
                </li>
              ))}
            </ol>
          </section>
        </div>
      </article>

      <HomeBand />
    </>
  );
}

export default function JournalPage({ params }: { params: Params }) {
  const parts = params.slug ?? [];
  if (parts.length === 0) return <ListPage />;
  const post = findPost(params);
  if (!post) notFound();
  return <PostPage post={post} />;
}
