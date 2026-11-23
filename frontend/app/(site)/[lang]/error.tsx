"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect } from "react";

import { LogoMark } from "@/components/Logo";
import { DEFAULT_LANG, getDict, isLang } from "@/lib/i18n";

// Ошибка на странице сайта (бэкенд вернул 5xx или не ответил вовремя): шапка и подвал остаются,
// вместо голой «Application error» — понятный текст на языке страницы и повтор.
// Ошибки самого layout (getSite) сюда не попадают — их ловит app/global-error.tsx.
export default function SiteError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const params = useParams<{ lang: string }>();
  const lang = isLang(params.lang ?? "") ? (params.lang as typeof DEFAULT_LANG) : DEFAULT_LANG;
  const t = getDict(lang);

  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <section className="flex min-h-[80svh] items-center bg-ink-950 pt-24 text-white">
      <div className="container-x flex flex-col items-start gap-6">
        <LogoMark className="h-16 w-16 text-brand" />
        <h1 className="font-display text-3xl font-medium sm:text-4xl">{t.error.title}</h1>
        <p className="max-w-xl text-lg text-white/70">{t.error.text}</p>
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={reset} className="btn-primary">{t.error.retry}</button>
          <Link href={`/${lang}`} className="btn-ghost-light">{t.cta.toHome}</Link>
        </div>
      </div>
    </section>
  );
}
