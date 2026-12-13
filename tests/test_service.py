from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from docx import Document
from openpyxl import load_workbook

from admissions.models import Campaign, Direction, Source, Tuition
from consultation.models import AuditEvent, Feedback, Membership, Message, StatusEvent, Ticket, Topic
from consultation.workflow import consume_daily
from muiv.context import PUBLIC_LINKS, WORKSPACES

User = get_user_model()
PASSWORD = "Case-Test-Example!2042"

@override_settings(DEMO_MODE=True)
class ServiceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_reference", verbosity=0)
        call_command("init_consultations", verbosity=0)
        cls.applicant = cls.make_user("test-applicant", Membership.Role.APPLICANT)
        cls.other = cls.make_user("other-applicant", Membership.Role.APPLICANT)
        cls.staff = cls.make_user("test-staff", Membership.Role.CONSULTANT)
        cls.other_staff = cls.make_user("other-staff", Membership.Role.CONSULTANT)
        cls.admin = cls.make_user("test-manager", Membership.Role.ADMINISTRATOR)
        cls.direction = Direction.objects.get(code="38.03.05")
        cls.topic = Topic.objects.get(label="Документы")
        cls.source = Source.objects.get(key="commission")
        cls.campaign = Campaign.objects.get(label="2026/2027")
        cls.private_ticket = Ticket.objects.create(owner=cls.other, topic=cls.topic, subject="Другое обращение")

    @staticmethod
    def make_user(username, role):
        user = User.objects.create_user(username=username, password=PASSWORD)
        Membership.objects.create(user=user, role=role)
        return user

    def authenticate(self, user):
        self.client.force_login(user)

    def form_data(self, subject="Электронная копия аттестата"):
        return {
            "topic": self.topic.pk, "direction": self.direction.pk, "subject": subject,
            "body": "Подойдет ли копия документа о предыдущем образовании?",
        }

    def new_ticket(self, subject="Электронная копия аттестата"):
        self.authenticate(self.applicant)
        response = self.client.post(reverse("new-ticket"), self.form_data(subject))
        self.assertEqual(response.status_code, 302)
        return Ticket.objects.get(subject=subject)

    def test_public_pages_and_navigation(self):
        for route, label in PUBLIC_LINKS:
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "<h1")
                self.assertContains(response, "Путь к странице")
                self.assertContains(response, label)
                for menu_route, _ in PUBLIC_LINKS:
                    self.assertContains(response, f'href="{reverse(menu_route)}"')

    def test_repeatable_reference_import_and_table_count(self):
        call_command("load_reference", verbosity=0)
        self.assertEqual(Direction.objects.count(), 18)
        self.assertEqual(Tuition.objects.count(), 28)
        tables = {name for name in connection.introspection.table_names()
                  if name.startswith(("admissions_", "consultation_"))}
        self.assertGreaterEqual(len(tables), 10)

    def test_catalog_accepts_cyrillic_uppercase_and_profile_search(self):
        response = self.client.get(reverse("programs"), {"q": "КИБЕРБЕЗОПАСНОСТЬ"})
        self.assertContains(response, "Прикладная информатика")
        self.assertNotContains(response, 'href="/programs/38.05.02/"')
        self.assertContains(self.client.get(reverse("program", args=["38.03.05"])), "Паспорт")

    def test_profile_from_another_direction_is_not_shown(self):
        profile = self.direction.profiles.first()
        response = self.client.get(reverse("program", args=["09.03.03"]), {"profile": profile.key})
        self.assertEqual(response.status_code, 404)

    def test_price_needs_year_direction_and_form(self):
        url = reverse("tuition")
        partial = self.client.get(url, {"direction": self.direction.pk})
        self.assertNotContains(partial, "166000")
        found = self.client.get(url, {
            "direction": self.direction.pk, "campaign": self.campaign.pk, "form": "Очная",
        })
        self.assertContains(found, "166000")
        self.assertContains(found, "2026/2027")
        self.assertContains(found, "Архивный тариф")
        not_found = self.client.get(url, {
            "direction": self.direction.pk, "campaign": 9999, "form": "Очная",
        })
        self.assertNotContains(not_found, "166000")

    def test_revoked_source_removes_price(self):
        Source.objects.filter(key="order_89_annex_1").update(confirmed=False)
        response = self.client.get(reverse("tuition"), {
            "direction": self.direction.pk, "campaign": self.campaign.pk, "form": "Очная",
        })
        self.assertNotContains(response, "166000")

    def test_calendar_requires_explicit_campaign(self):
        response = self.client.get(reverse("calendar"))
        self.assertNotContains(response, "2026-08-03")
        chosen = self.client.get(reverse("calendar"), {"campaign": self.campaign.pk})
        self.assertContains(chosen, "2026-08-03")
        self.assertContains(chosen, "Архив")

    def test_registration_login_and_logout(self):
        response = self.client.post(reverse("register"), {
            "username": "NEW-READER", "first_name": "Анна", "password1": PASSWORD, "password2": PASSWORD,
        })
        self.assertRedirects(response, reverse("cabinet-entry"), fetch_redirect_response=False)
        self.assertEqual(User.objects.get(username="new-reader").membership.role, Membership.Role.APPLICANT)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("home"))
        response = self.client.post(reverse("login"), {"username": "new-reader", "password": PASSWORD})
        self.assertEqual(response.status_code, 302)

    def test_all_role_pages_require_correct_role(self):
        roles = {"applicant": self.applicant, "consultant": self.staff, "administrator": self.admin}
        for role, links in WORKSPACES.items():
            for route, _ in links:
                with self.subTest(role=role, route=route):
                    self.client.logout()
                    self.assertEqual(self.client.get(reverse(route)).status_code, 302)
                    for other_role, user in roles.items():
                        self.authenticate(user)
                        result = self.client.get(reverse(route))
                        self.assertEqual(result.status_code, 200 if role == other_role else 403)

    def test_end_to_end_and_docx(self):
        ticket = self.new_ticket()
        self.assertTrue(ticket.demo)
        self.assertEqual(ticket.status, Ticket.Status.NEW)
        detail = reverse("my-ticket", args=[ticket.key])
        download = reverse("my-download", args=[ticket.key])
        self.assertEqual(self.client.get(download).status_code, 404)
        self.assertContains(self.client.get(detail), "Подойдет ли копия")
        self.authenticate(self.staff)
        staff_path = reverse("staff-ticket", args=[ticket.key])
        self.assertEqual(self.client.post(staff_path, {"action": "claim"}).status_code, 302)
        self.assertEqual(self.client.post(staff_path, {
            "action": "reply", "body": "Сверьте перечень документов по памятке.", "source": self.source.pk,
        }).status_code, 302)
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.ANSWERED)
        self.assertEqual(list(StatusEvent.objects.filter(ticket=ticket).values_list("current", flat=True)),
                         [Ticket.Status.NEW, Ticket.Status.ACTIVE, Ticket.Status.ANSWERED])
        self.authenticate(self.applicant)
        self.assertContains(self.client.get(detail), "Сверьте перечень документов")
        self.assertContains(self.client.get(detail), self.source.url)
        response = self.client.get(download)
        self.assertEqual(response.status_code, 200)
        doc = Document(BytesIO(b"".join(response.streaming_content)))
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("Сверьте перечень документов", text)
        self.assertIn("Учебное обращение", text)
        self.assertIn(self.source.url, text)
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_other_applicant_cannot_read_post_or_download(self):
        self.authenticate(self.applicant)
        url = reverse("my-ticket", args=[self.private_ticket.key])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {"body": "Чужой вопрос"}).status_code, 404)
        self.assertEqual(self.client.get(reverse("my-download", args=[self.private_ticket.key])).status_code, 404)
        self.assertFalse(self.private_ticket.posts.exists())

    def test_other_consultant_cannot_take_or_reply_to_assigned_ticket(self):
        ticket = self.new_ticket()
        url = reverse("staff-ticket", args=[ticket.key])
        self.authenticate(self.staff)
        self.client.post(url, {"action": "claim"})
        self.authenticate(self.other_staff)
        self.assertEqual(self.client.post(url, {"action": "claim"}).status_code, 302)
        self.assertEqual(self.client.post(url, {"action": "reply", "body": "Текст"}).status_code, 403)
        self.assertEqual(self.client.post(url, {"action": "status", "status": "closed"}).status_code, 403)
        ticket.refresh_from_db()
        self.assertEqual(ticket.assignee, self.staff)
        self.assertEqual(ticket.posts.filter(kind=Message.Kind.REPLY).count(), 0)

    def test_status_changes_and_follow_up(self):
        ticket = self.new_ticket()
        url = reverse("staff-ticket", args=[ticket.key])
        self.authenticate(self.staff)
        self.client.post(url, {"action": "claim"})
        self.client.post(url, {"action": "reply", "body": "Ответ"})
        self.authenticate(self.applicant)
        self.client.post(reverse("my-ticket", args=[ticket.key]), {"body": "Еще вопрос"})
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.ACTIVE)
        self.authenticate(self.staff)
        self.client.post(url, {"action": "status", "status": "closed"})
        ticket.refresh_from_db()
        self.assertEqual(ticket.status, Ticket.Status.CLOSED)
        self.authenticate(self.applicant)
        response = self.client.post(reverse("my-ticket", args=[ticket.key]), {"body": "Уточнение"})
        self.assertContains(response, "Обращение закрыто")
        self.assertFalse(ticket.posts.filter(body="Уточнение").exists())

    def test_spreadsheet_user_text_is_literal_and_export_is_private(self):
        ticket = self.new_ticket("=1+1")
        url = reverse("staff-export")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.authenticate(self.staff)
        response = self.client.get(url)
        workbook = load_workbook(BytesIO(b"".join(response.streaming_content)), read_only=True)
        rows = list(workbook.active.iter_rows())
        cell = next(row[3] for row in rows if row[0].value == ticket.number)
        self.assertEqual(cell.value, "=1+1")
        self.assertEqual(cell.data_type, "s")

    def test_feedback_and_admin_review(self):
        response = self.client.post(reverse("feedback"), {"text": "Полезно добавить сведения о приеме"})
        self.assertRedirects(response, reverse("feedback"))
        entry = Feedback.objects.get()
        self.authenticate(self.admin)
        self.assertContains(self.client.get(reverse("manage-feedback")), entry.text)
        self.assertEqual(self.client.post(reverse("manage-feedback-review", args=[entry.pk])).status_code, 302)
        entry.refresh_from_db()
        self.assertEqual(entry.status, Feedback.State.REVIEWED)
        self.assertTrue(AuditEvent.objects.filter(actor=self.admin).exists())

    def test_admin_edits_program_and_rejects_non_official_source(self):
        self.authenticate(self.admin)
        response = self.client.post(reverse("manage-section-edit", args=["programs", self.direction.pk]), {
            "code": self.direction.code, "title": self.direction.title, "level": self.direction.level,
            "source": self.source.pk, "published": "",
        })
        self.assertRedirects(response, reverse("manage-programs"))
        self.assertTrue(AuditEvent.objects.filter(actor=self.admin).exists())
        self.assertEqual(self.client.get(reverse("program", args=[self.direction.code])).status_code, 404)
        attempted = self.client.post(reverse("manage-section-new", args=["sources"]), {
            "key": "other", "title": "Сомнительная ссылка", "url": "https://example.com/",
            "checked_on": "2026-12-09", "status": "Проверено", "official": "on", "confirmed": "on",
        })
        self.assertContains(attempted, "официальный сайт МУИВ")
        self.assertFalse(Source.objects.filter(key="other").exists())
        self.assertEqual(self.client.get(reverse("manage-section-new", args=["unknown"])).status_code, 404)

    def test_wrong_csrf_and_empty_required_fields(self):
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.post(reverse("feedback"), {"text": "Без токена"}).status_code, 403)
        response = self.client.post(reverse("feedback"), {"text": ""})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Feedback.objects.exists())

    def test_daily_bound(self):
        self.assertTrue(consume_daily("test-bucket", 2))
        self.assertTrue(consume_daily("test-bucket", 2))
        self.assertFalse(consume_daily("test-bucket", 2))

    def test_account_pages_are_not_cached(self):
        for route in ("login", "register", "cabinet-entry"):
            with self.subTest(route=route):
                self.assertIn("no-store", self.client.get(reverse(route)).headers["Cache-Control"])
        self.assertNotIn("no-store", self.client.get(reverse("home")).headers.get("Cache-Control", ""))

    def test_invalid_export_filter_does_not_export_unfiltered_queue(self):
        self.authenticate(self.staff)
        response = self.client.get(reverse("staff-export"), {"status": "unexpected"})
        self.assertContains(response, "Проверьте фильтры", status_code=400)
        self.assertFalse(response.streaming)

    def test_queue_search_by_ticket_number_and_empty_number_marker(self):
        ticket = self.new_ticket("Текст заявления")
        self.authenticate(self.staff)
        url = reverse("staff-home")
        result = self.client.get(url, {"q": f"№ {ticket.number}"})
        self.assertContains(result, "Текст заявления")
        result = self.client.get(url, {"q": "№"})
        self.assertNotContains(result, "Текст заявления")

    def test_assigned_export_excludes_colleague_queue(self):
        mine = self.new_ticket("Только мое обращение")
        theirs = self.new_ticket("Обращение коллеги")
        for ticket, user in ((mine, self.staff), (theirs, self.other_staff)):
            Ticket.objects.filter(pk=ticket.pk).update(assignee=user, status=Ticket.Status.ACTIVE)
        self.authenticate(self.staff)
        response = self.client.get(reverse("staff-export"), {"scope": "assigned"})
        workbook = load_workbook(BytesIO(b"".join(response.streaming_content)), read_only=True)
        try:
            rows = list(workbook.active.values)
            self.assertEqual([row[3] for row in rows[1:]], [mine.subject])
        finally:
            workbook.close()

    def test_archive_export_contains_only_closed_tickets(self):
        closed = self.new_ticket("Закрытая консультация")
        self.new_ticket("Новая консультация")
        Ticket.objects.filter(pk=closed.pk).update(status=Ticket.Status.CLOSED)
        self.authenticate(self.staff)
        response = self.client.get(reverse("staff-export"), {"scope": "archive"})
        workbook = load_workbook(BytesIO(b"".join(response.streaming_content)), read_only=True)
        try:
            self.assertEqual([row[3] for row in list(workbook.active.values)[1:]], [closed.subject])
        finally:
            workbook.close()

    def test_assistant_limit_is_per_applicant_and_blocks_provider_call(self):
        from unittest.mock import patch
        self.authenticate(self.applicant)
        with override_settings(ASSISTANT_DAILY_LIMIT=1), patch("consultation.views.answer_question") as helper:
            answer = helper.return_value
            answer.status = "answered"
            self.client.post(reverse("assistant"), {"body": "Что с аттестатом?"})
            limited = self.client.post(reverse("assistant"), {"body": "Что с аттестатом?"})
            self.assertContains(limited, "Дневной лимит исчерпан")
            self.assertEqual(helper.call_count, 1)
            self.authenticate(self.other)
            self.client.post(reverse("assistant"), {"body": "Что с аттестатом?"})
            self.assertEqual(helper.call_count, 2)
