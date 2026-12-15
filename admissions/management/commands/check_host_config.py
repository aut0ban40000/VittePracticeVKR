from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Проверяет режим и базу перед миграциями на хостинге."

    def handle(self, *args, **options):
        if settings.LOCAL_MODE:
            raise CommandError("Для размещения установите DJANGO_LOCAL_MODE=0.")
        if settings.DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
            raise CommandError("Для размещения задайте DATABASE_URL с постоянной базой PostgreSQL.")
        self.stdout.write("Конфигурация стенда проверена.")
