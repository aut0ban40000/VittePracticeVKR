from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from consultation.models import DailyCounter


class ResetAssistantLimitTests(TestCase):
    def test_preserves_yesterday_and_other_account(self):
        alice = get_user_model().objects.create_user(username="alice")
        bob = get_user_model().objects.create_user(username="bob")
        today = timezone.localdate()
        keys = [(f"assistant:{alice.pk}", today), (f"assistant:{alice.pk}", today - timedelta(days=1)),
                (f"assistant:{bob.pk}", today), ("feedback:example", today)]
        counters = [DailyCounter.objects.create(bucket=bucket, date=date, count=12) for bucket, date in keys]
        call_command("reset_assistant_limit", "alice", stdout=StringIO())
        for counter, expected in zip(counters, [0, 12, 12, 12], strict=True):
            counter.refresh_from_db()
            self.assertEqual(counter.count, expected)

    @override_settings(LOCAL_MODE=False)
    def test_refuses_to_change_hosted_counters(self):
        with self.assertRaisesRegex(CommandError, "локальной SQLite"):
            call_command("reset_assistant_limit", "alice", stdout=StringIO())

    def test_reports_unknown_user_without_creating_data(self):
        with self.assertRaisesRegex(CommandError, "не найдена"):
            call_command("reset_assistant_limit", "missing", stdout=StringIO())
        self.assertFalse(DailyCounter.objects.exists())
