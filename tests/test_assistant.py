import json
from unittest.mock import patch
from urllib.error import HTTPError

from django.core.management import call_command
from django.test import TestCase

from admissions.models import Direction, Source
from consultation.assistant import UNAVAILABLE, answer_question, validate_answer
from consultation.config import GigaChatConfig
from consultation.gigachat_client import AUTH_URL, CHAT_URL, GigaChat, GigaChatError

class AssistantTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_reference", verbosity=0)
        cls.direction = Direction.objects.get(code="38.03.05")
        cls.source = Source.objects.get(key="commission")

    def test_anonymized_question_only_and_checked_links(self):
        user_text = "Меня зовут Анна Иванова, мой телефон +7 900 000 00 00, где документы?"
        payload = {"status": "answered", "answer": "Сверьте перечень документов.", "source_ids": ["commission"]}

        with patch.dict("os.environ", {"GIGACHAT_CREDENTIALS": "fixture-local-key"}), patch(
            "consultation.assistant.client_for",
        ) as factory:
            completion = factory.return_value.completion
            completion.return_value = json.dumps(payload)
            result = answer_question(user_text, self.direction)
            sent = completion.call_args.args[0]
            text = json.dumps(sent, ensure_ascii=False)
            self.assertNotIn("Анна", text)
            self.assertNotIn("+7 900", text)
            self.assertNotIn("fixture-local-key", text)
            self.assertIn("commission", text)
            self.assertEqual(result.status, "answered")
            self.assertEqual(result.sources[0].url, self.source.url)

    def test_invalid_json_and_unknown_sources_handoff(self):
        allowed = {self.source.key: self.source}
        for raw in (
            "bad json", "[]",
            '{"status":"answered","answer":"Ответ","source_ids":["outside"]}',
            '{"status":"answered","answer":"https://example.com","source_ids":["commission"]}',
            '{"status":"answered","answer":"Ответ","source_ids":[]}',
            '{"status":"answered","answer":"50 000 ₽","source_ids":["commission"]}',
        ):
            with self.subTest(raw=raw):
                self.assertEqual(validate_answer(raw, allowed).status, "handoff")

    def test_missing_credentials_and_transport_failure(self):
        with patch.dict("os.environ", {"GIGACHAT_CREDENTIALS": ""}):
            self.assertEqual(answer_question("Где посмотреть документы?", None).answer, UNAVAILABLE)
        with patch.dict("os.environ", {"GIGACHAT_CREDENTIALS": "fixture-local-key"}), patch(
            "consultation.assistant.client_for",
        ) as factory:
            factory.return_value.completion.side_effect = GigaChatError
            self.assertEqual(answer_question("Где посмотреть документы?", None).answer, UNAVAILABLE)

    def test_time_sensitive_question_uses_official_link(self):
        with patch("consultation.assistant.client_for") as factory:
            result = answer_question("Какая цена в новом году?", self.direction)
            self.assertEqual(result.status, "handoff")
            self.assertEqual(result.sources[0].key, "price_page")
            factory.assert_not_called()

    def test_oauth_refresh_on_401_and_credential_separation(self):
        client = GigaChat(GigaChatConfig("test-authorization"))
        rejection = HTTPError(CHAT_URL, 401, "Unauthorized", {}, None)
        with patch.object(client, "_request") as send:
            send.side_effect = [
                {"access_token": "old"}, rejection, {"access_token": "new"},
                {"choices": [{"message": {"content": "response"}}]},
            ]
            self.assertEqual(client.completion([{"role": "user", "content": "fixture"}]), "response")
            self.assertEqual([call.args[0] for call in send.call_args_list], [AUTH_URL, CHAT_URL, AUTH_URL, CHAT_URL])
            self.assertEqual(send.call_args_list[0].args[2]["Authorization"], "Basic test-authorization")
            self.assertEqual(send.call_args_list[-1].args[2]["Authorization"], "Bearer new")
            self.assertNotIn(b"test-authorization", send.call_args_list[-1].args[1])

    def test_no_retry_after_second_401(self):
        client = GigaChat(GigaChatConfig("test-authorization"))
        rejection = HTTPError(CHAT_URL, 401, "Unauthorized", {}, None)
        with patch.object(client, "_request") as send:
            send.side_effect = [{"access_token": "old"}, rejection, {"access_token": "new"}, rejection]
            with self.assertRaises(GigaChatError):
                client.completion([])
            self.assertEqual(send.call_count, 4)
