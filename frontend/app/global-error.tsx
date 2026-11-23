"use client";

import "./globals.css";

import { useEffect } from "react";

// Последний рубеж: ошибка в корневом layout сайта (например, бэкенд недоступен и не загрузились
// настройки сайта). Заменяет весь документ, поэтому свои <html>/<body> и текст сразу на трёх языках.
export default function GlobalError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  useEffect(() => {
    console.error(error);
  }, [error]);

  return (
    <html lang="ru">
      <body className="flex min-h-screen items-center bg-ink-950 text-white">
        <div className="container-x">
          <p className="text-sm font-semibold uppercase tracking-[0.2em] text-brand">MEMOR GROUP</p>
          <h1 className="mt-4 font-display text-4xl font-medium">Сайт временно недоступен</h1>
          <p className="mt-3 text-lg text-white/70">Sayt vaqtincha ishlamayapti · The site is temporarily unavailable</p>
          <div className="mt-8 flex flex-wrap gap-3">
            <button type="button" onClick={reset} className="btn-primary">Обновить · Yangilash · Retry</button>
            <a href="/ru" className="btn-ghost-light">На главную</a>
          </div>
        </div>
      </body>
    </html>
  );
}
