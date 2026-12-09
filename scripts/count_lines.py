"""Подсчет логических строк собственного приложения без тестов, данных и миграций."""
import io
import re
import tokenize
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_DIRS = ["muiv", "admissions", "consultation", "console"]
CLOSING_TAGS = re.compile(r"(?:</[a-zA-Z][\w:-]*\s*>\s*)+")
CONTROL_ONLY = re.compile(r"[\s{}()[\],;]+")
TEMPLATE_CONTROL_END = re.compile(r"{%\s*end\w+\s*%}(?:\s*{%\s*end\w+\s*%})*")

def python_lines(path):
    tokens = tokenize.generate_tokens(io.StringIO(path.read_text(encoding="utf-8")).readline)
    return sum(token.type == tokenize.NEWLINE for token in tokens)

def markup_lines(path):
    text = re.sub(r"<!--.*?-->|{%\s*comment\s*%}.*?{%\s*endcomment\s*%}",
                  "", path.read_text(encoding="utf-8"), flags=re.S)
    count = 0
    for line in text.splitlines():
        content = line.strip()
        if not content or CLOSING_TAGS.fullmatch(content) or TEMPLATE_CONTROL_END.fullmatch(content):
            continue
        if "<" in content or "{%" in content or "{{" in content:
            count += 1
    return count

def style_or_script(path):
    text = re.sub(r"/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
    count = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("//") or CONTROL_ONLY.fullmatch(line):
            continue
        count += 1
    return count

def main():
    python_files = [ROOT / "manage.py", ROOT / "run_local.py"]
    for folder in APP_DIRS:
        python_files.extend(path for path in (ROOT / folder).rglob("*.py") if "migrations" not in path.parts)
    groups = {
        "Python (логические инструкции)": sum(map(python_lines, python_files)),
        "Шаблоны HTML/Django": sum(map(markup_lines, (ROOT / "templates").rglob("*.html"))),
        "CSS": sum(map(style_or_script, (ROOT / "static").rglob("*.css"))),
        "JavaScript": sum(map(style_or_script, (ROOT / "static").rglob("*.js"))),
    }
    for label, amount in groups.items():
        print(f"{label}: {amount}")
    print(f"Всего: {sum(groups.values())}")
    print("Не учтены тесты, миграции, демонстрационные файлы и инструкции.")

if __name__ == "__main__":
    main()
