import type { Lang } from "@/lib/types";

/**
 * Кнопки «Оставить заявку» ведут на форму #lead текущей страницы. На страницах без формы
 * (404, дизайн-система) якорь никуда не вёл — тогда открываем форму на странице контактов.
 */
export function onLeadClick(e: React.MouseEvent<HTMLAnchorElement>, lang: Lang, push: (href: string) => void) {
  if (document.getElementById("lead")) return;
  e.preventDefault();
  push(`/${lang}/contacts#lead`);
}
