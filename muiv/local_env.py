"""Локальные настройки из .env. Переменные процесса имеют приоритет."""
import os
import re
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def load_local_env(path=ENV_FILE):
    if os.environ.get("DJANGO_LOCAL_MODE") == "0":
        return
    try:
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return
    for number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, sep, value = line.partition("=")
        name = name.strip()
        if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise ValueError(f"В .env на строке {number} ожидается запись ИМЯ=значение.")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(name, value)
