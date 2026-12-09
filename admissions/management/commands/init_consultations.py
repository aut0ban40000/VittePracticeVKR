from django.core.management.base import BaseCommand
from django.db import transaction

from admissions.models import FAQ
from consultation.models import ReplySnippet, Topic

class Command(BaseCommand):
    help = "Добавляет темы консультаций и заготовки ответов из справочника."

    @transaction.atomic
    def handle(self, *args, **options):
        for index, name in enumerate((
            "Документы", "Условия поступления", "Вступительные испытания",
            "Сроки приема", "Стоимость", "Формы обучения", "Другой вопрос",
        ), 1):
            Topic.objects.get_or_create(label=name, defaults={"position": index})

        entries = FAQ.objects.filter(key__in=["how_apply", "documents", "contacts", "appointment"])
        for entry in entries:
            ReplySnippet.objects.get_or_create(title=entry.question, defaults={
                "body": entry.answer, "source": entry.source, "position": entry.position,
            })
        self.stdout.write(self.style.SUCCESS("Темы и шаблоны подготовлены."))
