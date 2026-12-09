import os

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from admissions.models import Source
from consultation.models import Topic

class Command(BaseCommand):
    help = "Инициализирует новую базу стенда, сохраняя настроенный администратором справочник."

    @transaction.atomic
    def handle(self, *args, **options):
        if settings.LOCAL_MODE or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
            raise CommandError("Стенд запускается с DJANGO_LOCAL_MODE=0 и постоянной базой PostgreSQL.")
        if not Source.objects.exists():
            call_command("load_reference", stdout=self.stdout)
        if not Topic.objects.exists():
            call_command("init_consultations", stdout=self.stdout)
        if os.environ.get("MUIV_OPERATOR_USERNAME"):
            call_command("provision_operator", "administrator", stdout=self.stdout)
