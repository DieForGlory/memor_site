"""Доставка заявок в CRM: автоматический повтор при временных сбоях и лимит длины комментария."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app import integrations, outbound, site_settings
from app.db import SessionLocal
from app.models import Lead
from app.site_settings import IntegrationSettings

CRM_CFG = IntegrationSettings(crm_enabled=True, crm_url="https://crm.test", crm_api_key="k" * 24)


@pytest.fixture()
def crm(monkeypatch):
    """Подменяет CRM: ответы берутся из очереди state['responses'], запросы копятся в state['calls']."""
    state = {"responses": [], "calls": []}

    def send(method, url, **kwargs):
        state["calls"].append(kwargs.get("json"))
        resp = state["responses"].pop(0)
        if isinstance(resp, Exception):
            raise resp
        status, body = resp
        return httpx.Response(status, json=body, request=httpx.Request(method, url))

    monkeypatch.setattr(outbound, "_send", send)
    with SessionLocal() as db:
        # Заявки прошлых тестов закрываем, чтобы их повторы не съедали ответы этого теста
        db.query(Lead).update({Lead.status: "done"})
        site_settings.save(db, "integrations", CRM_CFG)
    yield state
    with SessionLocal() as db:
        site_settings.save(db, "integrations", IntegrationSettings())


def make_lead(**extra) -> int:
    with SessionLocal() as db:
        lead = Lead(kind="other", name="Покупатель", phone="+998 90 111 22 33", lang="ru", **extra)
        db.add(lead)
        db.commit()
        return lead.id


def delivery(lead_id: int) -> dict:
    with SessionLocal() as db:
        return db.get(Lead, lead_id).delivery


def later(minutes: float) -> datetime:
    return datetime.now(timezone.utc) + timedelta(minutes=minutes)


def test_crm_down_is_retried_until_delivered(crm):
    crm["responses"] = [httpx.ConnectError("refused"), (201, {"inquiry_id": 5, "deal_id": 9})]
    lead_id = make_lead()
    integrations.deliver_lead(lead_id)
    first = delivery(lead_id)["crm"]
    assert first["ok"] is False and first["retry"] is True and first["attempts"] == 1

    assert integrations.retry_failed_deliveries(later(1)) == 0  # пауза ещё не прошла
    assert integrations.retry_failed_deliveries(later(3)) == 1
    second = delivery(lead_id)["crm"]
    assert second["ok"] is True and second["attempts"] == 2
    assert "Обращение №5" in second["detail"]
    assert integrations.retry_failed_deliveries(later(500)) == 0  # доставленное не повторяется
    assert len(crm["calls"]) == 2


def test_crm_5xx_and_429_are_retried_400_is_not(crm):
    crm["responses"] = [(503, {}), (429, {"detail": "limit"}), (400, {"phone_number": ["Неверный номер"]})]
    a, b, c = make_lead(), make_lead(), make_lead()
    for lead_id in (a, b, c):
        integrations.deliver_lead(lead_id)
    assert delivery(a)["crm"]["retry"] is True
    assert delivery(b)["crm"]["retry"] is True
    rejected = delivery(c)["crm"]
    assert rejected["retry"] is False and "телефон" in rejected["detail"]


def test_retries_stop_after_last_attempt(crm):
    attempts = len(integrations.RETRY_DELAYS_MIN) + 1
    crm["responses"] = [(502, {})] * attempts
    lead_id = make_lead()
    integrations.deliver_lead(lead_id)
    when = datetime.now(timezone.utc)
    for _ in range(attempts + 2):
        when += timedelta(hours=4)
        integrations.retry_failed_deliveries(when)
    assert delivery(lead_id)["crm"]["attempts"] == attempts
    assert len(crm["calls"]) == attempts


def test_closed_or_old_leads_are_not_retried(crm):
    crm["responses"] = [httpx.ConnectError("refused")] * 2
    spam, old = make_lead(), make_lead()
    integrations.deliver_lead(spam)
    integrations.deliver_lead(old)
    with SessionLocal() as db:
        db.get(Lead, spam).status = "spam"
        db.get(Lead, old).created_at = datetime.now(timezone.utc) - timedelta(days=3)
        db.commit()
    assert integrations.retry_failed_deliveries(later(10)) == 0


def test_long_message_is_cut_to_crm_limit():
    payload = {"id": 7, "phone": "+998 90 111 22 33", "name": "Имя", "kind": "other", "kind_label": "Другое",
               "page_url": "https://memor-group.uz/ru/contacts", "message": "слово " * 600, "lang": "en"}
    body = integrations.crm_body(payload)
    assert len(body["notes"]) <= integrations.CRM_NOTES_MAX
    assert body["notes"].endswith(integrations.CRM_NOTES_CUT)
    assert "Страница: https://memor-group.uz/ru/contacts" in body["notes"]  # служебные строки не теряются
    assert "language" not in body  # английского в CRM нет
