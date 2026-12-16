from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from consultation.models import DailyCounter


class Command(BaseCommand):
    help = "Сбрасывает счетчик вопросов помощнику для одной локальной учетной записи."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        if not settings.LOCAL_MODE or settings.DATABASES["default"]["ENGINE"] != "django.db.backends.sqlite3":
            raise CommandError("Сброс из этой команды разрешен только для локальной SQLite.")
        user_id = get_user_model().objects.filter(username=options["username"]).values_list("pk", flat=True).first()
        if user_id is None:
            raise CommandError("Учетная запись не найдена.")
        count = DailyCounter.objects.filter(bucket=f"assistant:{user_id}", date=timezone.localdate()).update(count=0)
        if count:
            self.stdout.write("Счетчик вопросов на сегодня сброшен.")
        else:
            self.stdout.write("На сегодня счетчика еще нет.")
