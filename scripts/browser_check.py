"""Проверка работающего локального стенда. Использует отдельную временную БД."""
import argparse
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DEMO_PASSWORD = "Muiv-Local-2026!"
PUBLIC = {
    "home": "/", "programs": "/programs/", "program": "/programs/38.03.05/",
    "profile-program": "/programs/38.03.05/?profile=profile_38_03_05_1",
    "forms": "/study-forms/", "apply": "/how-to-apply/", "documents": "/documents/",
    "exams": "/exams/", "calendar": "/calendar/?campaign=1",
    "tuition": "/tuition/?direction=1&campaign=1&form=Очная",
    "faq": "/faq/", "contacts": "/contacts/", "feedback": "/feedback/",
    "login": "/sign-in/", "register": "/registration/",
}
SCREENS = {
    "demo-abiturient": {
        "cabinet": "/cabinet/", "my-questions": "/cabinet/questions/",
        "new-question": "/cabinet/questions/new/?program=38.03.05",
        "guides": "/cabinet/guides/", "cabinet-profile": "/cabinet/profile/",
        "assistant": "/cabinet/assistant/",
    },
    "demo-consultant": {
        "staff": "/staff/", "assigned": "/staff/assigned/", "archive": "/staff/archive/",
        "snippets": "/staff/snippets/", "staff-profile": "/staff/profile/",
    },
    "demo-admin": {
        "users": "/manage/users/", "manage-programs": "/manage/programs/",
        "manage-guides": "/manage/guides/", "manage-sources": "/manage/sources/",
        "journal": "/manage/journal/", "review-feedback": "/manage/feedback/",
        "edit-program": "/manage/programs/1/", "edit-source": "/manage/sources/1/",
        "edit-guide": "/manage/guides/1/", "edit-user": "/manage/users/1/",
        "new-program": "/manage/programs/new/", "new-source": "/manage/sources/new/",
        "new-guide": "/manage/guides/new/",
    },
}
MOBILE = {"home", "program", "documents", "cabinet", "new-question",
          "staff", "staff-question", "assistant", "users"}

def runtime_env(database):
    env = os.environ.copy()
    # Пустые значения в окружении имеют приоритет над .env проекта.
    env.update(DATABASE_URL="", GIGACHAT_CREDENTIALS="", DJANGO_SECRET_KEY="",
               DJANGO_LOCAL_MODE="1", DJANGO_DEBUG="0", MUIV_DEMO_MODE="1", MUIV_SQLITE_PATH=str(database))
    return env

def choose_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

def wait_until_ready(origin):
    opener = build_opener(ProxyHandler({}))
    for _ in range(60):
        try:
            with opener.open(origin, timeout=1) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(.15)
    raise RuntimeError("Локальный сервер не запустился.")

def sign_in(page, origin, username):
    page.goto(origin + "/sign-in/")
    page.get_by_label("Имя для входа", exact=True).fill(username)
    page.get_by_label("Пароль", exact=True).fill(DEMO_PASSWORD)
    page.get_by_role("button", name="Войти", exact=True).click()
    assert "/sign-in/" not in page.url, page.url

def verify_screen(page, origin, path, output=None):
    response = page.goto(origin + path)
    assert response.status == 200, (path, response.status)
    assert page.get_by_role("heading", level=1).count() == 1, path
    assert page.get_by_role("navigation", name="Путь к странице").is_visible(), path
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), path
    if output:
        page.screenshot(path=str(output), full_page=True, animations="disabled")

def capture(browser, origin, viewport, output=None):
    page = browser.new_page(viewport=viewport)
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    width = viewport["width"]

    def screenshot(name):
        return output / f"{width}-{name}.png" if output and (width >= 1000 or name in MOBILE) else None

    for name, path in PUBLIC.items():
        verify_screen(page, origin, path, screenshot(name))

    page.goto(origin)
    page.keyboard.press("Tab")
    assert page.locator(":focus").inner_text() == "К содержанию"
    page.keyboard.press("Enter")
    assert page.locator(":focus").get_attribute("id") == "main"
    if width < 600:
        button = page.get_by_role("button", name="Разделы справочника")
        button.focus()
        page.keyboard.press("Enter")
        assert page.get_by_role("navigation", name="Основное меню").is_visible()
        page.keyboard.press("Escape")
        assert not page.get_by_role("navigation", name="Основное меню").is_visible()
    page.context.clear_cookies()
    for role, pages in SCREENS.items():
        sign_in(page, origin, role)
        for name, path in pages.items():
            verify_screen(page, origin, path, screenshot(name))
        if role == "demo-consultant":
            page.goto(origin + "/staff/")
            question = page.get_by_role("link", name="Документы для поступления после колледжа")
            verify_screen(page, origin, question.get_attribute("href"), screenshot("staff-question"))
            page.goto(origin + "/staff/assigned/")
            assigned = page.get_by_role("link", name="Документы и способы подачи", exact=True)
            verify_screen(page, origin, assigned.get_attribute("href"), screenshot("staff-compose"))
            assert page.get_by_label("Ответ абитуриенту").is_visible()
        if role == "demo-abiturient":
            page.goto(origin + "/cabinet/questions/")
            question = page.get_by_role("link", name="Копия аттестата при подаче заявления")
            verify_screen(page, origin, question.get_attribute("href"), screenshot("my-question"))
        page.context.clear_cookies()
    assert not errors, errors
    page.context.close()

def journey(browser, origin):
    page = browser.new_page(accept_downloads=True)
    sign_in(page, origin, "demo-abiturient")
    page.goto(origin + "/programs/38.03.05/")
    assert page.get_by_role("heading", name="Документы для поступления").is_visible()
    page.get_by_role("link", name="Задать вопрос консультанту").click()
    assert page.get_by_label("Программа").locator("option:checked").inner_text().startswith("38.03.05")
    title = "Можно ли подать копию документа о предыдущем образовании при поступлении на выбранный профиль?"
    page.get_by_label("Тема").select_option(label="Документы")
    page.get_by_label("Заголовок").fill(title)
    page.get_by_label("Ваш вопрос").fill("Достаточно ли приложить копию аттестата при подаче заявления?")
    page.get_by_role("button", name="Отправить вопрос").click()
    assert page.get_by_text("Вопрос отправлен.").is_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    detail = page.url
    page.context.clear_cookies()
    sign_in(page, origin, "demo-reader")
    response = page.goto(detail)
    assert response.status == 404
    response = page.goto(detail + "answer.docx")
    assert response.status == 404
    page.context.clear_cookies()
    sign_in(page, origin, "demo-consultant")
    page.get_by_role("link", name=title).click()
    page.get_by_role("button", name="Взять в работу").click()
    page.get_by_label("Ответ абитуриенту").fill("Для подачи ознакомьтесь с памяткой приемной комиссии.")
    page.get_by_role("button", name="Отправить ответ").click()
    assert page.get_by_text("Ответ отправлен в кабинет").is_visible()
    page.goto(origin + "/staff/")
    with page.expect_download() as downloaded:
        page.get_by_role("link", name="Скачать отчет XLSX").click()
    assert downloaded.value.suggested_filename.endswith(".xlsx")
    page.context.clear_cookies()
    sign_in(page, origin, "demo-abiturient")
    page.goto(detail)
    assert page.get_by_text("Для подачи ознакомьтесь").is_visible()
    with page.expect_download() as downloaded:
        page.get_by_role("link", name="Скачать ответ в Word").click()
    assert downloaded.value.suggested_filename.endswith(".docx")
    page.goto(origin + "/cabinet/assistant/")
    page.get_by_label("Вопрос помощнику").fill("Где проверить список документов?")
    page.get_by_role("button", name="Получить ответ").click()
    assert page.get_by_text("Помощник сейчас недоступен.").is_visible()
    assert page.get_by_role("link", name="Задать вопрос консультанту").is_visible()
    page.context.close()

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--application-python", default=sys.executable)
    parser.add_argument("--chromium-path")
    parser.add_argument("--engine", choices=("chromium", "chrome", "firefox", "msedge", "yandex"), default="chromium")
    parser.add_argument("--browser-path")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    output = args.screenshots.resolve() if args.screenshots else None
    if output:
        output.mkdir(parents=True, exist_ok=True)
    python = os.path.abspath(args.application_python)
    with tempfile.TemporaryDirectory() as scratch:
        env = runtime_env(Path(scratch) / "browser.sqlite3")
        origin = f"http://127.0.0.1:{choose_port()}"
        def manage(*command):
            subprocess.run([python, "manage.py", *command], cwd=ROOT, env=env, check=True,
                           stdout=subprocess.DEVNULL)
        manage("migrate", "--noinput")
        manage("init_demo")
        with (Path(scratch) / "server.log").open("w+", encoding="utf-8") as log:
            server = subprocess.Popen(
                [python, "manage.py", "runserver", origin.split("://")[1], "--noreload", "--insecure"],
                cwd=ROOT, env=env, stdout=log, stderr=log,
            )
            try:
                wait_until_ready(origin)
                with sync_playwright() as pw:
                    if args.engine == "firefox":
                        browser = pw.firefox.launch(executable_path=args.browser_path)
                    else:
                        browser = pw.chromium.launch(
                            executable_path=args.browser_path or args.chromium_path,
                            args=["--no-sandbox", "--disable-dev-shm-usage"],
                        )
                    capture(browser, origin, {"width": 1440, "height": 1000}, output)
                    capture(browser, origin, {"width": 390, "height": 844}, output)
                    journey(browser, origin)
                    print(f"{args.engine} {browser.version}: 42 экрана на каждой ширине, "
                          "клавиатура, консультация, права, DOCX/XLSX и отказ помощника — успешно.")
                    browser.close()
            except Exception:
                log.seek(0)
                print(log.read()[-6000:], file=sys.stderr)
                raise
            finally:
                server.terminate()
                server.wait(timeout=10)

if __name__ == "__main__":
    main()
