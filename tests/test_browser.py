"""Six real Chromium scenarios; no skipped browser tests in the default suite."""

from io import BytesIO
from pathlib import Path
from threading import Thread

import pytest
from playwright.sync_api import expect, sync_playwright
from pypdf import PdfReader
from werkzeug.serving import make_server

from judge_helper import create_app


pytestmark = pytest.mark.browser


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def live_url(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


@pytest.fixture
def page(browser, live_url):
    Path("artifacts").mkdir(exist_ok=True)
    context = browser.new_context(base_url=live_url, viewport={"width": 1440, "height": 1000}, locale="ru-RU", reduced_motion="reduce")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(live_url)
    expect(page.locator("#auth-submit")).to_be_enabled()
    yield page
    assert not errors, f"Uncaught JavaScript errors: {errors}"
    context.close()


def register(page):
    page.get_by_role("button", name="Нет аккаунта? Зарегистрироваться").click()
    page.get_by_label("Email", exact=True).fill("browser@example.org")
    page.get_by_label("Пароль", exact=True).fill("BrowserPass123")
    page.get_by_role("button", name="Создать аккаунт", exact=True).click()
    expect(page.locator("#workspace")).to_be_visible()
    expect(page.locator("#stat-participants")).to_have_text("0")


def add(page, first="Анна", last="Иванова", category="Дети", comment=""):
    page.locator("#add-participant").click()
    page.get_by_label("Имя", exact=True).fill(first)
    page.get_by_label("Фамилия", exact=True).fill(last)
    page.locator("#participant-category").select_option(category)
    page.locator("#comment").fill(comment)
    page.get_by_role("button", name="Сохранить участника", exact=True).click()
    expect(page.locator("#participant-dialog")).not_to_be_visible()
    card = page.locator(".participant-card").filter(has=page.get_by_role("heading", name=f"{last} {first}", exact=True))
    expect(card).to_be_visible()
    return card


def score(page, card, technique="8", artistry="9"):
    card.get_by_role("button", name="Выставить оценки", exact=True).click()
    page.get_by_label("Техника", exact=True).fill(technique)
    page.get_by_label("Артистизм", exact=True).fill(artistry)
    page.get_by_role("button", name="Сохранить оценки", exact=True).click()
    expect(page.locator("#score-dialog")).not_to_be_visible()
    expect(card.locator(".total b")).not_to_have_text("—")


def test_browser_complete_judging_and_pdf(page):
    register(page)
    card = add(page)
    score(page, card, "8", "8.01")
    expect(card.locator(".total b")).to_have_text("8.01")
    expect(page.locator("#stat-scored")).to_have_text("1")
    page.get_by_role("button", name="Результаты", exact=True).click()
    expect(page.locator("#results-body tr")).to_have_count(1)
    expect(page.locator("#results-body tr td").last).to_have_text("8.01")
    expect(page.locator("#chart progress")).to_have_attribute("value", "8.01")
    with page.expect_download() as info:
        page.get_by_role("link", name="Скачать PDF-протокол ↗").click()
    pdf = Path(info.value.path()).read_bytes()
    text = "".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
    assert "Иванова Анна" in text and "8.01" in text and "browser@example.org" in text


def test_browser_edit_delete_and_validation(page):
    register(page)
    card = add(page)
    card.get_by_role("button", name="Редактировать", exact=True).click()
    page.get_by_label("Имя", exact=True).fill("Вера")
    page.locator("#participant-category").select_option("Юниоры")
    page.get_by_role("button", name="Сохранить участника", exact=True).click()
    card = page.locator(".participant-card").filter(has_text="Иванова Вера")
    expect(card).to_contain_text("Юниоры")
    card.get_by_role("button", name="Выставить оценки", exact=True).click()
    page.get_by_label("Техника", exact=True).fill("11")
    page.get_by_label("Артистизм", exact=True).fill("5")
    page.get_by_role("button", name="Сохранить оценки", exact=True).click()
    assert not page.get_by_label("Техника", exact=True).evaluate("el => el.checkValidity()")
    page.get_by_label("Техника", exact=True).fill("10")
    page.get_by_role("button", name="Сохранить оценки", exact=True).click()
    expect(card.locator(".total b")).to_have_text("7.50")
    card.get_by_role("button", name="Удалить", exact=True).click()
    page.locator("#delete-dialog").get_by_role("button", name="Отмена", exact=True).click()
    expect(card).to_be_visible()
    card.get_by_role("button", name="Удалить", exact=True).click()
    page.locator("#delete-dialog").get_by_role("button", name="Удалить участника", exact=True).click()
    expect(page.locator(".participant-card")).to_have_count(0)
    expect(page.locator("#stat-participants")).to_have_text("0")


def test_browser_ranking_filters_and_notification_preferences(page):
    register(page)
    score(page, add(page, last="Яковлева"), "9", "9")
    score(page, add(page, last="Абрамова"), "8", "8")
    score(page, add(page, last="Взрослая", category="Взрослые"), "10", "10")
    page.locator("#tab-results").click()
    page.locator("#category-filter").select_option("Дети")
    expect(page.locator("#results-body tr")).to_have_count(2)
    expect(page.locator("#results-body tr").first).to_contain_text("Яковлева")
    page.locator("#sort-results").select_option("name")
    expect(page.locator("#results-body tr").first).to_contain_text("Абрамова")
    expect(page.locator("#results-body tr").first.locator("td").first).to_have_text("2")
    page.locator("#tab-notifications").click()
    expect(page.locator("#notifications-list li")).to_have_count(6)
    with page.expect_response(lambda r: "/api/notifications/settings" in r.url and r.request.method == "PATCH") as saved:
        page.locator("#notifications-enabled").uncheck()
    assert saved.value.status == 200
    page.locator("#tab-participants").click()
    page.locator("#category-filter").select_option("")
    add(page, first="Глеб", last="Без уведомления")
    page.locator("#tab-notifications").click()
    expect(page.locator("#notifications-list li")).to_have_count(6)
    page.locator("#read-notifications").click()
    expect(page.locator("#notifications-list .unread")).to_have_count(0)


def test_browser_mobile_keyboard_and_accessible_structure(page):
    page.set_viewport_size({"width": 390, "height": 844})
    register(page)
    page.locator("#add-participant").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#participant-dialog")).to_be_visible()
    expect(page.locator("#first-name")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.locator("#participant-dialog")).not_to_be_visible()
    card = add(page, first="А" * 80, last="Б" * 80, comment="Клуб " * 100)
    score(page, card)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Horizontal page overflow"
    assert page.locator("html").get_attribute("lang") == "ru"
    assert page.locator("h1:visible").count() == 1
    assert page.locator("input:visible:not([type=hidden])").evaluate_all(
        "els => els.every(el => el.labels.length > 0)"
    )
    page.locator("#tab-results").click()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    Path("artifacts").mkdir(exist_ok=True)
    page.screenshot(path="artifacts/mobile.png", full_page=True)


def test_browser_untrusted_text_is_inert_and_security_headers(page):
    register(page)
    payload = '<img src=x onerror="window.hacked=1">'
    card = add(page, first="Ольга", last="Тест", comment=payload)
    expect(card.locator(".card-comment")).to_have_text(payload)
    assert card.locator("img").count() == 0
    assert page.evaluate("window.hacked") is None
    response = page.request.get("/api/participants")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert page.request.post("/api/participants", data={"first_name": "hack"}).status == 403


def test_browser_logout_login_and_restart_preserves_data(page, app, live_url):
    register(page)
    card = add(page, first="Глеб", last="Сохранённый")
    score(page, card, "7.20", "8.40")
    page.reload()
    expect(page.locator(".participant-card")).to_contain_text("Сохранённый Глеб")
    page.locator("#logout").click()
    expect(page.locator("#auth-view")).to_be_visible()
    page.get_by_label("Email", exact=True).fill("browser@example.org")
    page.get_by_label("Пароль", exact=True).fill("BrowserPass123")
    page.get_by_role("button", name="Войти", exact=True).click()
    expect(page.locator(".total b")).to_have_text("7.80")
    restarted = create_app(dict(app.config))
    client = restarted.test_client()
    token = client.get("/api/session").json["csrf_token"]
    assert client.post("/auth/login", json={"email": "browser@example.org", "password": "BrowserPass123"}, headers={"X-CSRF-Token": token}).status_code == 200
    assert client.get("/api/results").json["results"][0]["total"] == 7.8
    page.screenshot(path="artifacts/desktop.png", full_page=True)
