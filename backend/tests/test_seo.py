"""SEO: свои тексты у объектов, услуг и страниц, картинка для соцсетей, коды подтверждения, сводка в админке."""
import pytest

from app import site_settings
from app.db import SessionLocal
from app.site_settings import IntegrationSettings
from tests.conftest import png_bytes


@pytest.fixture()
def restore_settings():
    with SessionLocal() as db:
        site, integ = site_settings.load(db, "site"), site_settings.load(db, "integrations")
    yield
    with SessionLocal() as db:
        site_settings.save(db, "site", site)
        site_settings.save(db, "integrations", integ)


def warnings(admin) -> list[str]:
    return [w["text"] for w in admin.get("/api/admin/dashboard").json()["warnings"]]


def test_project_seo_override_only_in_its_language(admin, client):
    res = admin.post("/api/admin/projects", json={
        "title": {"ru": "ЖК SEO", "uz": "SEO turar-joy"}, "sector": "commercial",
        "seo_title": {"ru": "  Жилой комплекс SEO в Ташкенте  "}, "seo_description": {"ru": "Описание для поиска"}})
    assert res.status_code == 201, res.text
    p = res.json()
    assert p["seo_title"] == {"ru": "Жилой комплекс SEO в Ташкенте"}

    ru = client.get(f"/api/public/projects/{p['slug']}?lang=ru").json()
    assert ru["seo_title"].startswith("Жилой комплекс SEO") and ru["seo_description"]
    # На узбекской странице русский SEO-текст не подставляется — сайт возьмёт автоматический
    uz = client.get(f"/api/public/projects/{p['slug']}?lang=uz").json()
    assert uz["seo_title"] == "" and uz["seo_description"] == ""


def test_seo_text_length_limited(admin):
    res = admin.post("/api/admin/projects", json={"title": {"ru": "ЖК"}, "seo_title": {"ru": "я" * 201}})
    assert res.status_code == 422
    res = admin.post("/api/admin/services", json={"title": {"ru": "Кровля"}, "seo_description": {"en": "x" * 501}})
    assert res.status_code == 422


def test_service_seo_override(admin, client):
    svc = admin.post("/api/admin/services", json={
        "title": {"ru": "Фасады SEO"}, "seo_title": {"ru": "Фасадные работы под ключ"}}).json()
    data = client.get(f"/api/public/services/{svc['slug']}?lang=ru").json()
    assert data["seo_title"].replace("\xa0", " ") == "Фасадные работы под ключ" and data["seo_description"] == ""


def test_page_seo_texts_and_share_image(admin, client, restore_settings, media_dir):
    current = admin.get("/api/admin/settings/site").json()
    current["seo_pages"] = {
        "projects": {"title": {"ru": "Объекты MEMOR — портфолио", "en": " "}, "description": {"ru": "Все объекты"}},
        "secret": {"title": {"ru": "лишняя страница"}},
        "about": {"title": {}, "description": {}},
    }
    current["seo_image"] = "../../etc/passwd"  # путь картинки форма не задаёт
    res = admin.put("/api/admin/settings/site", json=current)
    assert res.status_code == 200, res.text
    saved = res.json()
    assert saved["seo_pages"] == {"projects": {"title": {"ru": "Объекты MEMOR — портфолио"},
                                               "description": {"ru": "Все объекты"}}}
    assert saved["seo_image"] == ""

    res = admin.post("/api/admin/settings/site/seo-image", files={"file": ("og.png", png_bytes(size=(1200, 630)), "image/png")})
    assert res.status_code == 200, res.text
    image = res.json()["seo_image"]
    assert image.startswith("seo/") and (media_dir / image).is_file()

    site = client.get("/api/public/site?lang=ru").json()
    assert site["seo_image"] == f"/media/{image}"
    assert site["seo_pages"]["projects"]["title"].startswith("Объекты MEMOR")
    assert client.get("/api/public/site?lang=en").json()["seo_pages"]["projects"]["title"] == ""

    # Сохранение формы не стирает загруженную картинку
    form = admin.get("/api/admin/settings/site").json()
    assert admin.put("/api/admin/settings/site", json=form).json()["seo_image"] == image
    assert admin.delete("/api/admin/settings/site/seo-image").json()["seo_image"] == ""
    assert not (media_dir / image).exists()


def test_verification_codes(admin, client, restore_settings):
    base = IntegrationSettings().model_dump()
    res = admin.put("/api/admin/settings/integrations", json={
        **base, "google_site_verification": '<meta name="google-site-verification" content="AbC-123_xyzQWERTY" />',
        "yandex_verification": " 0123456789abcdef "})
    assert res.status_code == 200, res.text
    assert res.json()["google_site_verification"] == "AbC-123_xyzQWERTY"
    assert client.get("/api/public/site").json()["verification"] == {
        "google": "AbC-123_xyzQWERTY", "yandex": "0123456789abcdef"}

    for bad in ('"><script>alert(1)</script>', "abc"):
        res = admin.put("/api/admin/settings/integrations", json={**base, "yandex_verification": bad})
        assert res.status_code == 422, bad


def test_sitemap_has_images(admin, client):
    p = admin.post("/api/admin/projects", json={"title": {"ru": "ЖК с обложкой"}}).json()
    admin.post(f"/api/admin/projects/{p['id']}/photos", files=[("files", ("c.png", png_bytes(), "image/png"))])
    data = client.get("/api/public/sitemap").json()
    item = next(x for x in data["projects"] if x["slug"] == p["slug"])
    assert item["image"].startswith("/media/projects/")
    assert all({"slug", "image"} <= set(s) for s in data["services"])


def test_dashboard_seo_checklist(admin, restore_settings):
    with SessionLocal() as db:
        site_settings.save(db, "integrations", IntegrationSettings())
        s = site_settings.load(db, "site")
        s.seo_title = {"ru": "Очень длинный заголовок сайта, который поисковик точно обрежет многоточием в выдаче"}
        site_settings.save(db, "site", s)
    texts = warnings(admin)
    assert any("Google Search Console и Яндекс Вебмастер" in t for t in texts)
    assert any("статистика" in t for t in texts)
    assert any("длиннее 60" in t for t in texts)

    with SessionLocal() as db:
        site_settings.save(db, "integrations", IntegrationSettings(
            google_site_verification="AbC-123_xyzQWERTY", yandex_verification="0123456789abcdef",
            yandex_metrika_id="98765432"))
    texts = warnings(admin)
    assert not any("Search Console" in t or "статистика" in t for t in texts)
