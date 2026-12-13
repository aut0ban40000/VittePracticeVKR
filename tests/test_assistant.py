import json
import ssl
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from admissions.models import Direction, Source
from consultation.assistant import UNAVAILABLE, answer_question, validate_answer
from consultation.config import GigaChatConfig
from consultation.models import Membership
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
            '{"status":"answered","answer":"HTTPS://example.com","source_ids":["commission"]}',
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
            self.assertEqual(result.status, "official")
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

    def test_tls_stays_enabled_without_external_crt(self):
        client = GigaChat(GigaChatConfig("test-authorization", ca_file="/nonexistent/muiv-root.crt"))
        from urllib.request import HTTPSHandler
        from consultation.trusted_root import RUSSIAN_TRUSTED_ROOT

        context = next(handler._context for handler in client.opener.handlers
                       if isinstance(handler, HTTPSHandler))
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertIn(ssl.PEM_cert_to_DER_cert(RUSSIAN_TRUSTED_ROOT.strip()),
                      context.get_ca_certs(binary_form=True))

    def test_diagnostics_name_stage_and_do_not_disclose_error_body(self):
        client = GigaChat(GigaChatConfig("test-authorization"))
        with patch.object(client, "_request", side_effect=URLError(TimeoutError())):
            with self.assertRaisesRegex(GigaChatError, "Получение токена: истекло время ожидания"):
                client.completion([])
        rejection = HTTPError(CHAT_URL, 403, "private provider data", {}, None)
        with patch.object(client, "_request", side_effect=[{"access_token": "temporary-token"}, rejection]):
            with self.assertRaisesRegex(GigaChatError, "^Запрос к модели: HTTP 403\\.$"):
                client.completion([])

    def test_applicant_form_accepts_fenced_json_with_official_source(self):
        applicant = get_user_model().objects.create_user(username="help-test")
        Membership.objects.create(user=applicant, role=Membership.Role.APPLICANT)
        self.client.force_login(applicant)
        reply = json.dumps({
            "status": "answered",
            "answer": "Заявление можно подать через Госуслуги.",
            "source_ids": ["commission"],
        }, ensure_ascii=False)
        with patch.dict("os.environ", {"GIGACHAT_CREDENTIALS": "fixture-local-key"}), patch.object(
            GigaChat, "_request", side_effect=[
                {"access_token": "test-token"},
                {"choices": [{"message": {"content": f"```json\n{reply}\n```"}}]},
            ],
        ) as send:
            response = self.client.post(reverse("assistant"), {
                "body": "Можно ли подать заявление через Госуслуги?",
            })
        self.assertContains(response, "Ответ по справочнику")
        self.assertContains(response, "Заявление можно подать через Госуслуги.")
        self.assertEqual(send.call_count, 2)

    def test_outside_question_does_not_read_external_configuration(self):
        with patch("consultation.assistant.GigaChatConfig.from_env") as config:
            result = answer_question("Какое кино посмотреть вечером?", None)
        config.assert_not_called()
        self.assertEqual(result.status, "outside")
        self.assertIn("поступлении", result.heading)

    def test_token_error_does_not_display_diagnostic_on_public_page(self):
        with patch.dict("os.environ", {"GIGACHAT_CREDENTIALS": "fixture-local-key"}), patch(
                "consultation.assistant.client_for") as factory:
            factory.return_value.completion.side_effect = GigaChatError("Получение токена: HTTP 401")
            with self.assertLogs("consultation.assistant", level="WARNING") as diagnostic:
                result = answer_question("Где посмотреть документы?", None)
        self.assertEqual(result.status, "unavailable")
        self.assertEqual(result.answer, UNAVAILABLE)
        self.assertIn("HTTP 401", diagnostic.output[0])
        self.assertNotIn("HTTP 401", result.answer)

    def test_classifies_contact_before_submission_if_user_asks_where_to_call(self):
        from consultation.assistant import anonymized_intent
        self.assertEqual(anonymized_intent("Куда позвонить после подачи через Госуслуги?")[0], "contact")

    def test_recognizes_power_of_attorney_without_submission_keyword(self):
        from consultation.assistant import anonymized_intent
        self.assertEqual(anonymized_intent("Можно ли поступить по доверенности?")[0], "channel")
