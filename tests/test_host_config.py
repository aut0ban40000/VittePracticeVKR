from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from unittest.mock import patch


class HostConfigurationTests(SimpleTestCase):
    @override_settings(LOCAL_MODE=True)
    def test_refuses_local_mode(self):
        with self.assertRaisesRegex(CommandError, "DJANGO_LOCAL_MODE=0"):
            call_command("check_host_config", stdout=StringIO())

    @override_settings(LOCAL_MODE=False)
    def test_refuses_sqlite_on_host_before_migrations(self):
        with patch.dict("django.conf.settings.DATABASES", {"default": {"ENGINE": "django.db.backends.sqlite3"}}):
            with self.assertRaisesRegex(CommandError, "PostgreSQL"):
                call_command("check_host_config", stdout=StringIO())

    @override_settings(LOCAL_MODE=False)
    def test_accepts_host_configuration_without_contacting_database(self):
        with patch.dict("django.conf.settings.DATABASES", {"default": {"ENGINE": "django.db.backends.postgresql"}}):
            output = StringIO()
            call_command("check_host_config", stdout=output)
            self.assertIn("Конфигурация стенда проверена.", output.getvalue())
