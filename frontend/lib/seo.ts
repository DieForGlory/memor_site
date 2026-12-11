import "server-only";

import type { Metadata } from "next";

import { SITE_URL } from "./api";
import { LANGS } from "./i18n";
import type { Lang, SeoPageKey, SiteInfo } from "./types";
import { plain } from "./typography";

const OG_LOCALE: Record<Lang, string> = { ru: "ru_RU", uz: "uz_UZ", en: "en_US" };

/** Описание для поисковиков: без переносов и разметки, не длиннее ~200 символов (по границе слова). */
export function clip(text: string, max = 200): string {
  const clean = plain(text).replace(/\s+/g, " ").trim();
  if (clean.length <= max) return clean;
  const cut = clean.slice(0, max);
  return `${cut.slice(0, Math.max(cut.lastIndexOf(" "), max - 30)).replace(/[\s,.;:—-]+$/, "")}…`;
}

/** Канонический адрес и языковые версии (hreflang), x-default — русская. */
export function alternates(lang: Lang, path: string): Metadata["alternates"] {
  return {
    canonical: `/${lang}${path}`,
    languages: { ...Object.fromEntries(LANGS.map((l) => [l, `/${l}${path}`])), "x-default": `/ru${path}` },
  };
}

/** Свои заголовок и описание страницы из админки (Сайт и контакты → SEO страниц). */
export function pageSeo(site: SiteInfo, key: SeoPageKey): { title: string; description: string } {
  return site.seo_pages?.[key] ?? { title: "", description: "" };
}

interface PageMeta {
  lang: Lang;
  /** Путь без языка: "" для главной, "/projects/slug" */
  path: string;
  site: SiteInfo;
  /** Автоматический заголовок — к нему шаблон добавит название компании */
  title?: string;
  description?: string;
  /** Заголовок и описание из админки: заголовок выводится как есть, без названия компании */
  seoTitle?: string;
  seoDescription?: string;
  /** Картинка для соцсетей; нет — общая из админки */
  image?: string | null;
  type?: "website" | "article";
}

/** Метаданные страницы сайта: title, description, canonical + hreflang, Open Graph и Twitter. */
export function pageMeta({ lang, path, site, title, description, seoTitle, seoDescription, image, type = "website" }: PageMeta): Metadata {
  const autoTitle = title ? plain(title) : "";
  const fullTitle = seoTitle || (autoTitle ? `${autoTitle} — ${site.company_name}` : site.seo_title || site.company_name);
  const desc = clip(seoDescription || description || site.seo_description || "");
  const images = [image || site.seo_image].filter((x): x is string => !!x);
  return {
    ...(seoTitle ? { title: { absolute: seoTitle } } : autoTitle ? { title: autoTitle } : {}),
    description: desc || undefined,
    alternates: alternates(lang, path),
    openGraph: {
      type,
      siteName: site.company_name,
      locale: OG_LOCALE[lang],
      alternateLocale: LANGS.filter((l) => l !== lang).map((l) => OG_LOCALE[l]),
      url: `/${lang}${path}`,
      title: fullTitle,
      description: desc || undefined,
      images,
    },
    twitter: {
      card: images.length ? "summary_large_image" : "summary",
      title: fullTitle,
      description: desc || undefined,
      images,
    },
  };
}

/** Абсолютный адрес для разметки schema.org (там нужны полные URL). */
export function absUrl(path: string): string {
  return /^https?:\/\//.test(path) ? path : `${SITE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
}

/** Организация для schema.org: подрядчик с контактами и соцсетями. */
export function organizationLd(site: SiteInfo, lang: Lang): Record<string, unknown> {
  const sameAs = [site.telegram_url, site.instagram_url, site.facebook_url, site.youtube_url].filter((u) => /^https?:\/\//.test(u));
  return {
    "@context": "https://schema.org",
    "@type": "GeneralContractor",
    "@id": `${SITE_URL}/#organization`,
    name: site.company_name,
    ...(site.legal_name ? { legalName: site.legal_name } : {}),
    url: `${SITE_URL}/${lang}`,
    logo: `${SITE_URL}/icon.svg`,
    ...(site.seo_image ? { image: absUrl(site.seo_image) } : {}),
    ...(site.seo_description ? { description: clip(site.seo_description, 300) } : {}),
    ...(site.phones.length ? { telephone: site.phones[0] } : {}),
    ...(site.email ? { email: site.email } : {}),
    ...(site.address ? { address: { "@type": "PostalAddress", streetAddress: site.address, addressCountry: "UZ" } } : {}),
    ...(site.lat != null && site.lng != null ? { geo: { "@type": "GeoCoordinates", latitude: site.lat, longitude: site.lng } } : {}),
    ...(site.founded_year ? { foundingDate: String(site.founded_year) } : {}),
    ...(site.phones.length > 1
      ? { contactPoint: site.phones.map((telephone) => ({ "@type": "ContactPoint", telephone, contactType: "customer service" })) }
      : {}),
    ...(sameAs.length ? { sameAs } : {}),
  };
}

/** Хлебные крошки для schema.org: последний пункт без ссылки — текущая страница. */
export function breadcrumbsLd(crumbs: { href?: string; label: string }[]): Record<string, unknown> {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: crumbs.map((c, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: plain(c.label),
      ...(c.href ? { item: absUrl(c.href) } : {}),
    })),
  };
}
