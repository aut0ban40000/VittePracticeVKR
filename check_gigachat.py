"""Один контрольный запрос к модели. Запускается без базы данных и Django."""
import sys

from consultation.config import GigaChatConfig
from consultation.gigachat_client import GigaChat, GigaChatError
from muiv.local_env import load_local_env


def main():
    try:
        load_local_env()
        config = GigaChatConfig.from_env()
        if not config.credentials:
            raise GigaChatError("Не задан GIGACHAT_CREDENTIALS. Проверьте .env рядом с manage.py.")
        print(f"Модель: {config.model}", flush=True)
        print("Проверяю получение токена и ответ модели…", flush=True)
        GigaChat(config).completion([{"role": "user", "content": "Ответь одним словом: Привет."}])
    except (GigaChatError, OSError, ValueError) as error:
        print(f"Ошибка: {error}")
        return 1
    print("GigaChat ответил: ключ, получение токена и запрос к модели работают.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
