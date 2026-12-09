import os
from dataclasses import dataclass, field

@dataclass(frozen=True)
class GigaChatConfig:
    credentials: str = field(repr=False)
    scope: str = "GIGACHAT_API_PERS"
    model: str = "GigaChat-2-Max"
    ca_file: str = ""
    timeout: float = 6.0

    @classmethod
    def from_env(cls):
        return cls(
            credentials=os.environ.get("GIGACHAT_CREDENTIALS", "").strip(),
            scope=os.environ.get("GIGACHAT_SCOPE", "GIGACHAT_API_PERS").strip(),
            model=os.environ.get("GIGACHAT_MODEL", "GigaChat-2-Max").strip(),
            ca_file=os.environ.get("GIGACHAT_CA_FILE", "").strip(),
        )
