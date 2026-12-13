import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

@dataclass(frozen=True)
class GigaChatConfig:
    credentials: str = field(repr=False)
    scope: str = "GIGACHAT_API_PERS"
    model: str = "GigaChat-3-Ultra"
    ca_file: str = ""
    timeout: float = 45.0

    @classmethod
    def from_env(cls):
        ca_file = os.environ.get("GIGACHAT_CA_FILE", "").strip()
        if ca_file:
            path = Path(ca_file).expanduser()
            ca_file = str(path if path.is_absolute() else PROJECT_ROOT / path)
        return cls(
            credentials=os.environ.get("GIGACHAT_CREDENTIALS", "").strip(),
            scope=os.environ.get("GIGACHAT_SCOPE", "GIGACHAT_API_PERS").strip(),
            model=os.environ.get("GIGACHAT_MODEL", "GigaChat-3-Ultra").strip(),
            ca_file=ca_file,
        )
