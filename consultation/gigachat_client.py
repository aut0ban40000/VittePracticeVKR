import json
import socket
import ssl
import time
import uuid
from pathlib import Path
from threading import RLock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from consultation.trusted_root import RUSSIAN_TRUSTED_ROOT

AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
CHAT_URL = "https://api.giga.chat/v1/chat/completions"


class GigaChatError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class GigaChat:
    """Серверный клиент OAuth → REST. Токен хранится только в памяти процесса."""

    def __init__(self, config):
        self.config = config
        self.token = ""
        self.expires = 0.0
        self.lock = RLock()
        try:
            context = ssl.create_default_context()
            context.load_verify_locations(cadata=RUSSIAN_TRUSTED_ROOT)
            if config.ca_file and Path(config.ca_file).is_file():
                context.load_verify_locations(cafile=config.ca_file)
        except (OSError, ValueError):
            raise GigaChatError("Настройка TLS: не удалось загрузить сертификат.") from None
        self.opener = build_opener(NoRedirect(), HTTPSHandler(context=context))

    def _request(self, url, body, headers):
        request = Request(url, data=body, headers=headers, method="POST")
        with self.opener.open(request, timeout=self.config.timeout) as response:
            data = response.read(128 * 1024 + 1)
        if len(data) > 128 * 1024:
            raise GigaChatError("Ответ сервиса слишком велик.")
        return json.loads(data)

    def _authorize(self, rejected=None):
        with self.lock:
            if self.token and time.monotonic() < self.expires and self.token != rejected:
                return self.token
            payload = self._request(AUTH_URL, urlencode({"scope": self.config.scope}).encode(), {
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": "Basic " + self.config.credentials,
                "RqUID": str(uuid.uuid4()),
            })
            token = payload["access_token"]
            if not isinstance(token, str) or not token or any(char.isspace() for char in token):
                raise GigaChatError("Сервис не выдал токен.")
            lifetime = (float(payload["expires_at"]) / 1000 - time.time()) if payload.get("expires_at") else 1400
            self.token = token
            self.expires = time.monotonic() + max(0, min(1400, lifetime - 30))
            return token

    def _completion(self, token, body):
        result = self._request(CHAT_URL, body, {
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        })
        content = result["choices"][0]["message"]["content"]
        if not isinstance(content, str) or not content.strip():
            raise GigaChatError("Модель вернула пустой ответ.")
        return content

    @staticmethod
    def _at_stage(stage, action, *args, retry_401=False):
        try:
            return action(*args)
        except HTTPError as exc:
            if retry_401 and exc.code == 401:
                raise
            message = f"HTTP {exc.code}"
        except (URLError, OSError) as exc:
            reason = exc.reason if isinstance(exc, URLError) else exc
            if isinstance(reason, ssl.SSLError):
                message = "ошибка TLS"
            elif isinstance(reason, TimeoutError):
                message = "истекло время ожидания"
            elif isinstance(reason, socket.gaierror):
                message = "не удалось определить адрес сервера (DNS)"
            else:
                message = "сетевая ошибка"
        except GigaChatError as exc:
            message = str(exc)
        except (ValueError, TypeError, KeyError, IndexError):
            message = "неожиданный формат ответа"
        raise GigaChatError(f"{stage}: {message}.") from None

    def completion(self, messages):
        if not self.config.credentials:
            raise GigaChatError("В настройках нет GIGACHAT_CREDENTIALS.")
        body = json.dumps({
            "model": self.config.model,
            "messages": messages,
            "temperature": 0.15,
            "max_tokens": 550,
        }, ensure_ascii=False).encode("utf-8")
        token = self._at_stage("Получение токена", self._authorize)
        try:
            return self._at_stage("Запрос к модели", self._completion, token, body, retry_401=True)
        except HTTPError:
            token = self._at_stage("Обновление токена", self._authorize, token)
        return self._at_stage("Запрос к модели", self._completion, token, body)
