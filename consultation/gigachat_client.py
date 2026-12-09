import json
import ssl
import time
import uuid
from threading import RLock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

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
        context = ssl.create_default_context()
        if config.ca_file:
            context.load_verify_locations(cafile=config.ca_file)
        self.opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=context))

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
        return result["choices"][0]["message"]["content"]

    def completion(self, messages):
        if not self.config.credentials:
            raise GigaChatError("Помощник недоступен.")
        body = json.dumps({
            "model": self.config.model,
            "messages": messages,
            "temperature": 0.15,
            "max_tokens": 550,
        }, ensure_ascii=False).encode("utf-8")
        try:
            token = self._authorize()
            try:
                return self._completion(token, body)
            except HTTPError as exc:
                if exc.code != 401:
                    raise
            return self._completion(self._authorize(rejected=token), body)
        except (URLError, OSError, ValueError, TypeError, KeyError, IndexError) as exc:
            raise GigaChatError("Не удалось получить ответ помощника.") from exc
