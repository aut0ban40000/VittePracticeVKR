"""Подготавливает локальную учебную базу и запускает сервис на Windows или Linux."""
import argparse
import ast
import os
import sys
import webbrowser
from pathlib import Path, PurePosixPath
from threading import Timer
from zipfile import BadZipFile, ZipFile

from muiv.local_env import load_local_env

REQUIRED_PYTHON = (3, 14, 10)
HERE = Path(__file__).resolve().parent

def import_example_key(archive_path):
    with ZipFile(archive_path) as archive:
        files = [item for item in archive.infolist()
                 if PurePosixPath(item.filename).name == "gigachat_demo.py" and item.file_size < 200_000]
        if len(files) != 1:
            raise ValueError("В архиве должен быть один файл gigachat_demo.py.")
        tree = ast.parse(archive.read(files[0]).decode("utf-8-sig"))
    for statement in tree.body:
        if isinstance(statement, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "AUTHORIZATION_KEY" for target in statement.targets
        ):
            key = ast.literal_eval(statement.value)
            if isinstance(key, str) and key and not any(char.isspace() for char in key):
                os.environ["GIGACHAT_CREDENTIALS"] = key
                return
    raise ValueError("Не найдена строка AUTHORIZATION_KEY.")

def main():
    if sys.version_info[:3] != REQUIRED_PYTHON:
        raise SystemExit("Для этого проекта запустите Python 3.14.10.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gigachat-example", type=Path, help="ZIP с примером GigaChat, если ключ не задан в .env.")
    parser.add_argument("--no-browser", action="store_true", help="Не открывать стартовую страницу автоматически.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Укажите порт от 1024 до 65535.")
    load_local_env()
    if args.gigachat_example and not os.getenv("GIGACHAT_CREDENTIALS"):
        try:
            import_example_key(args.gigachat_example)
        except (OSError, BadZipFile, ValueError, SyntaxError):
            parser.error("Не удалось прочитать архив с примером GigaChat.")
    from django.core.management import call_command
    import django

    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "muiv.settings")
    os.environ["DJANGO_LOCAL_MODE"] = "1"
    os.environ.setdefault("DJANGO_DEBUG", "0")
    os.environ.setdefault("MUIV_DEMO_MODE", "1")
    os.environ.setdefault("MUIV_SQLITE_PATH", str(HERE / "db.sqlite3"))
    django.setup()
    call_command("migrate", interactive=False)
    from admissions.models import Direction
    from consultation.models import Membership

    if not Direction.objects.exists() or not Membership.objects.filter(demo=True).exists():
        call_command("init_demo")
    address = f"127.0.0.1:{args.port}"
    print(f"Приемный справочник МУИВ: http://{address}/", flush=True)
    if not args.no_browser:
        timer = Timer(.9, webbrowser.open, args=(f"http://{address}/",))
        timer.daemon = True
        timer.start()
    call_command("runserver", address, use_reloader=False, insecure_serving=True)

if __name__ == "__main__":
    main()
