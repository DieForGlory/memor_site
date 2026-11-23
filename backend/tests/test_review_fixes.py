"""Исправления по ревью: сессии и смена пароля, устойчивость к ответам CRM, обработка картинок,
сид --reset, просроченные документы, очистка лимитера."""
from datetime import date, timedelta

import httpx
from fastapi.testclient import TestClient
from PIL import ImageOps

from app import crm_catalog, outbound, seed, site_settings
from app.db import SessionLocal
from app.main import app
from app.models import Document, Lead, Setting, User
from app.routers import public
from app.routers.auth import login_limiter
from app.security import RateLimiter, hash_password
from app.site_settings import IntegrationSettings
from tests.conftest import HEADERS, png_bytes


def make_user(email: str, password: str) -> None:
    with SessionLocal() as db:
        db.add(User(email=email, name="Второй", password_hash=hash_password(password)))
        db.commit()


def login(email: str, password: str) -> TestClient:
    login_limiter._hits.clear()
    c = TestClient(app)
    res = c.post("/api/auth/login", json={"email": email, "password": password}, headers=HEADERS)
    assert res.status_code == 200, res.text
    c.headers.update(HEADERS)
    return c


def test_password_change_ends_other_sessions_but_keeps_current():
    make_user("second@test.uz", "first-password-123")
    current = login("second@test.uz", "first-password-123")
    stolen = login("second@test.uz", "first-password-123")
    assert stolen.get("/api/auth/me").status_code == 200

    res = current.post("/api/auth/password",
                       json={"current_password": "first-password-123", "new_password": "second-password-456"})
    assert res.status_code == 200, res.text
    assert current.get("/api/auth/me").status_code == 200  # свой браузер получил новый токен
    assert stolen.get("/api/auth/me").status_code == 401   # остальные сессии закрыты


def test_admin_resetting_password_logs_that_user_out(admin):
    make_user("third@test.uz", "third-password-123")
    other = login("third@test.uz", "third-password-123")
    with SessionLocal() as db:
        uid = db.query(User.id).filter(User.email == "third@test.uz").scalar()
    res = admin.put(f"/api/admin/users/{uid}", json={
        "email": "third@test.uz", "name": "Третий", "is_active": True, "password": "reset-by-admin-789"})
    assert res.status_code == 200, res.text
    assert other.get("/api/auth/me").status_code == 401
    assert admin.get("/api/auth/me").status_code == 200


def test_unknown_email_still_checks_a_password(client, monkeypatch):
    from app import security
    calls = []
    real = security.verify_password
    monkeypatch.setattr(security, "verify_password", lambda p, h: calls.append(h) or real(p, h))
    login_limiter._hits.clear()
    res = client.post("/api/auth/login", json={"email": "nobody@test.uz", "password": "whatever-123"},
                      headers=HEADERS)
    assert res.status_code == 401
    assert calls, "для несуществующего email пароль тоже проверяется (вхолостую)"


def test_rate_limiter_forgets_idle_keys(monkeypatch):
    from app import security
    now = [1000.0]
    monkeypatch.setattr(security.time, "monotonic", lambda: now[0])
    rl = RateLimiter(limit=2, window=10)
    for i in range(50):
        rl.allow(f"10.0.0.{i}")
    now[0] += 11
    rl.allow("10.0.1.1")
    assert set(rl._hits) == {"10.0.1.1"}


def test_bad_exif_gives_400_not_500(admin, monkeypatch):
    pid = admin.post("/api/admin/projects", json={"title": {"ru": "ЖК EXIF"}, "sector": "commercial"}).json()["id"]

    def broken(im):
        raise SyntaxError("corrupt EXIF")

    monkeypatch.setattr(ImageOps, "exif_transpose", broken)
    res = admin.post(f"/api/admin/projects/{pid}/photos",
                     files=[("files", ("x.png", png_bytes(), "image/png"))])
    assert res.status_code == 201, res.text
    assert res.json()["errors"] and not res.json()["project"]["photos"]
    svc = admin.post("/api/admin/services", json={"title": {"ru": "Кровля"}, "icon": "roof"}).json()
    res = admin.post(f"/api/admin/services/{svc['id']}/image", files={"file": ("x.png", png_bytes(), "image/png")})
    assert res.status_code == 400


def test_malformed_crm_response_does_not_lose_lead(client, monkeypatch):
    """CRM ответила списком вместо объекта — каталог недоступен, но заявка сохраняется."""
    cfg = IntegrationSettings(crm_catalog_enabled=True, crm_url="https://crm.test", crm_api_key="k" * 24)
    with SessionLocal() as db:
        site_settings.save(db, "integrations", cfg)
    crm_catalog.reset_cache()

    def send(method, url, params=None, headers=None, timeout=None):
        body = [{"id": 7, "name": "ЖК", "layout": 5}] if "properties" in url else {"results": [{"id": 7}]}
        if url.endswith("/projects/7/"):
            body = ["not", "a", "dict"]
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(outbound, "_send", send)
    monkeypatch.setattr(public, "deliver_lead", lambda lead_id: None)
    try:
        assert client.get("/api/public/realty").json()["available"] is False
        public.lead_limiter._hits.clear()
        res = client.post("/api/public/leads", json={
            "kind": "apartment", "name": "Покупатель", "phone": "+998 90 111 22 33", "lang": "ru",
            "crm_project_id": 7})
        assert res.status_code == 201, res.text
        with SessionLocal() as db:
            assert db.get(Lead, res.json()["id"]).crm_project_id is None
    finally:
        with SessionLocal() as db:
            site_settings.save(db, "integrations", IntegrationSettings())
        crm_catalog.reset_cache()


def test_seed_reset_keeps_integrations(monkeypatch):
    with SessionLocal() as db:
        site_settings.save(db, "integrations", IntegrationSettings(telegram_bot_token="123:abc"))
        site_settings.save(db, "site", site_settings.SiteSettings())
        seed.wipe(db)
        assert db.get(Setting, "site") is None
        assert site_settings.load(db, "integrations").telegram_bot_token == "123:abc"
        site_settings.save(db, "integrations", IntegrationSettings())


def test_expired_documents_hidden_on_site(client):
    today = date.today()
    with SessionLocal() as db:
        db.add_all([
            Document(title={"ru": "Действующий"}, is_published=True, valid_until=today + timedelta(days=30)),
            Document(title={"ru": "Бессрочный"}, is_published=True, valid_until=None),
            Document(title={"ru": "Просроченный"}, is_published=True, valid_until=today - timedelta(days=1)),
        ])
        db.commit()
    titles = {d["title"] for d in client.get("/api/public/documents?lang=ru").json()}
    assert {"Действующий", "Бессрочный"} <= titles and "Просроченный" not in titles
    home_titles = {d["title"] for d in client.get("/api/public/home?lang=ru").json()["documents"]}
    assert "Просроченный" not in home_titles
