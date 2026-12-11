"""SEO-сводка для главной админки: чего не хватает сайту, чтобы его хорошо находили поисковики."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import site_settings
from .i18n import LANGS
from .models import Project, Service

# Сколько символов поисковики показывают в выдаче; длиннее — обрежут многоточием
TITLE_LIMIT = 60
DESCRIPTION_LIMIT = 160
OTHER_LANGS = tuple(lang for lang in LANGS if lang != "ru")


def _too_long(texts: list[dict], limit: int) -> int:
    return sum(1 for value in texts for text in (value or {}).values() if len(text) > limit)


def _items(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def seo_warnings(db: Session, projects: list[Project]) -> list[dict]:
    site = site_settings.load(db, "site")
    integ = site_settings.load(db, "integrations")
    services = db.scalars(select(Service)).all()
    published = [p for p in projects if p.is_published]
    live_services = [s for s in services if s.is_published]
    out: list[dict] = []

    def add(level: str, text: str, link: str) -> None:
        out.append({"level": level, "text": f"SEO: {text}", "link": link})

    missing_consoles = [name for name, code in (("Google Search Console", integ.google_site_verification),
                                                ("Яндекс Вебмастер", integ.yandex_verification)) if not code]
    if missing_consoles:
        add("warning", f"сайт не подтверждён в {' и '.join(missing_consoles)} — добавьте код подтверждения",
            "/admin/integrations")
    if not integ.yandex_metrika_id and not integ.google_analytics_id:
        add("warning", "не подключена статистика — укажите счётчик Яндекс Метрики или Google Analytics",
            "/admin/integrations")
    if not site.seo_title.get("ru") or not site.seo_description.get("ru"):
        add("warning", "не заполнены заголовок и описание сайта для поисковиков", "/admin/settings")
    if not site.seo_image:
        add("info", "нет картинки для соцсетей — её показывают при отправке ссылки в Telegram и соцсетях",
            "/admin/settings")

    no_text = [p for p in published if not p.description.get("ru")]
    if no_text:
        add("warning", f"без описания {_items(len(no_text), 'объект', 'объектов')} — поисковикам нечего показать",
            "/admin/projects")
    no_tr = [p for p in published if p.description.get("ru") and not all(p.description.get(l) for l in OTHER_LANGS)]
    if no_tr:
        add("info", f"описание не переведено на узбекский или английский: {_items(len(no_tr), 'объект', 'объектов')}",
            "/admin/projects")
    svc_no_text = [s for s in live_services if not s.description.get("ru")]
    svc_no_tr = [s for s in live_services if s.description.get("ru") and not all(
        s.description.get(l) and s.title.get(l) for l in OTHER_LANGS)]
    if svc_no_text:
        add("warning", f"без описания {_items(len(svc_no_text), 'услуга', 'услуг(и)')}", "/admin/services")
    if svc_no_tr:
        add("info", f"не переведены на узбекский или английский: {_items(len(svc_no_tr), 'услуга', 'услуг(и)')}",
            "/admin/services")

    titles = [site.seo_title, *(page.title for page in site.seo_pages.values()),
              *(p.seo_title for p in published), *(s.seo_title for s in live_services)]
    descriptions = [site.seo_description, *(page.description for page in site.seo_pages.values()),
                    *(p.seo_description for p in published), *(s.seo_description for s in live_services)]
    long_titles = _too_long(titles, TITLE_LIMIT)
    long_descriptions = _too_long(descriptions, DESCRIPTION_LIMIT)
    if long_titles or long_descriptions:
        parts = []
        if long_titles:
            parts.append(f"заголовков длиннее {TITLE_LIMIT} символов: {long_titles}")
        if long_descriptions:
            parts.append(f"описаний длиннее {DESCRIPTION_LIMIT} символов: {long_descriptions}")
        add("info", f"{'; '.join(parts)} — поисковики обрежут их многоточием", "/admin/settings")
    return out
