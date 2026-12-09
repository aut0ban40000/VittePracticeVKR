import os
import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from consultation.models import Membership

class Command(BaseCommand):
    help = "Создает первого администратора или консультанта по переменным окружения."

    def add_arguments(self, parser):
        parser.add_argument("role", choices=["administrator", "consultant"])

    @transaction.atomic
    def handle(self, *args, **options):
        username = os.environ.get("MUIV_OPERATOR_USERNAME", "").strip().lower()
        password = os.environ.get("MUIV_OPERATOR_PASSWORD", "")
        name = os.environ.get("MUIV_OPERATOR_NAME", "").strip()[:120]
        if not re.fullmatch(r"[a-z0-9._-]{3,60}", username) or not password:
            raise CommandError("Проверьте MUIV_OPERATOR_USERNAME и MUIV_OPERATOR_PASSWORD.")
        user_model = get_user_model()
        if existing := user_model.objects.select_for_update().filter(username=username).first():
            if Membership.objects.filter(user=existing, role=options["role"], demo=False).exists():
                self.stdout.write("Учетная запись с этой ролью уже подготовлена.")
                return
            raise CommandError("Учетная запись существует. Измените роль в панели управления.")
        user = user_model(username=username, first_name=name)
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError("Пароль не прошел проверку Django.") from exc
        user.set_password(password)
        user.save()
        Membership.objects.create(user=user, role=options["role"])
        self.stdout.write(self.style.SUCCESS("Учетная запись подготовлена."))
