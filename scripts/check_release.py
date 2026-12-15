"""Проверка состава файлов, подготовленных к публикации."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DENY_NAMES = {".env", "db.sqlite3", "db.sqlite3-shm", "db.sqlite3-wal", "db.sqlite3-journal"}
DENY_SUFFIXES = {".key", ".pfx", ".p12"}
DENY_DIRS = {".venv", "__pycache__", "test-results", "staticfiles"}


def blocked_paths(paths):
    for name in paths:
        path = Path(name)
        if (path.name in DENY_NAMES or (path.name.startswith(".env.") and path.name != ".env.example")
                or path.suffix.casefold() in DENY_SUFFIXES or DENY_DIRS.intersection(path.parts)
                or path.name.endswith(".git.bundle")):
            yield name


def main():
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode("utf-8").split("\0")
    blocked = sorted(blocked_paths(name for name in tracked if name))
    if blocked:
        print("Исключите из Git перед публикацией:")
        print("\n".join(blocked))
        return 1
    print("Рабочие базы, закрытые настройки и файлы Git-архивов в индексе не найдены.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
