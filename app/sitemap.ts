import type { MetadataRoute } from 'next';
import { getPublishedPosts } from './lib/journal/posts.mjs';
import { journal, site } from '../site.config.mjs';

/* sitemap.xml. 예전에는 public/sitemap.xml 을 손으로 적어 두었다.
   글이 게시될 때마다 주소가 늘어나므로 빌드할 때 만들도록 바꿨다(기존 두 주소와 값은 site.config.mjs 에 그대로 옮겼다).

   - 첫 화면과 파트너 화면은 늘 들어간다.
   - 글 창고 목록과 글은 게시된 글이 있을 때만 들어간다. 초안은 어떤 빌드에서도 들어가지 않는다.
   - robots.txt 는 public/robots.txt 그대로다(이미 이 파일의 주소를 가리키고 있다). */

export const dynamic = 'force-static';

type Frequency = NonNullable<MetadataRoute.Sitemap[number]['changeFrequency']>;

export default function sitemap(): MetadataRoute.Sitemap {
  const posts = getPublishedPosts();
  const entries: MetadataRoute.Sitemap = site.pages.map((page) => ({
    url: `${site.url}${page.path}`,
    lastModified: page.lastModified,
    changeFrequency: page.changeFrequency as Frequency,
    priority: page.priority
  }));

  if (posts.length > 0) {
    entries.push({
      url: `${site.url}${journal.path}`,
      lastModified: posts[0].date,
      changeFrequency: 'weekly',
      priority: 0.7
    });
    for (const post of posts) {
      entries.push({
        url: `${site.url}${journal.path}${post.slug}/`,
        lastModified: post.date,
        changeFrequency: 'monthly',
        priority: 0.6
      });
    }
  }
  return entries;
}
