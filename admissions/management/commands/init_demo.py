from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from admissions.models import Direction, Source
from consultation.models import Feedback, Membership, Ticket, Topic
from consultation.workflow import claim, open_ticket, reply, update_status

DEMO_PASSWORD = "Muiv-Local-2026!"
USERS = {
    "demo-abiturient": ("Анна", Membership.Role.APPLICANT),
    "demo-reader": ("Алексей", Membership.Role.APPLICANT),
    "demo-consultant": ("Мария", Membership.Role.CONSULTANT),
    "demo-admin": ("Оператор", Membership.Role.ADMINISTRATOR),
}

class Command(BaseCommand):
    help = "Создает учебные учетные записи и примеры обращений для локальной демонстрации."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.LOCAL_MODE or not settings.DEMO_MODE:
            raise CommandError("Команда доступна только на локальном учебном стенде.")
        call_command("load_reference", stdout=self.stdout)
        call_command("init_consultations", stdout=self.stdout)
        users = {}
        user_model = get_user_model()
        for username, (name, role) in USERS.items():
            user, created = user_model.objects.get_or_create(username=username, defaults={"first_name": name})
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save(update_fields=["password"])
                Membership.objects.create(user=user, role=role, demo=True)
            elif not Membership.objects.filter(user=user, role=role, demo=True).exists():
                raise CommandError(f"Имя {username} уже используется другой учетной записью.")
            users[username] = user

        student = users["demo-abiturient"]
        second = users["demo-reader"]
        consultant = users["demo-consultant"]
        source = Source.objects.get(key="commission")
        direction = Direction.objects.get(code="38.03.05")
        topic = Topic.objects.get(label="Документы")
        cases = [
            (student, "Копия аттестата при подаче заявления",
             "Можно ли при подаче заявления приложить копию аттестата?",
             "В памятке приемной комиссии указано, что для подачи заявления достаточно копии "
             "документа о предыдущем образовании с приложением. Условия зачисления проверьте по правилам приема.",
             Ticket.Status.ANSWERED),
            (student, "Документы для поступления после колледжа",
             "Где посмотреть, какие документы нужны после окончания колледжа?", "", Ticket.Status.NEW),
            (second, "Запись на личный прием",
             "Куда написать для предварительной записи на личный прием?",
             "Приемная комиссия указывает адрес info@muiv.ru для предварительной записи.",
             Ticket.Status.CLOSED),
            (second, "Документы и способы подачи",
             "Можно ли подать документы на бакалавриат через Госуслуги?", "", Ticket.Status.ACTIVE),
        ]
        for owner, subject, body, response, status in cases:
            if Ticket.objects.filter(owner=owner, subject=subject, demo=True).exists():
                continue
            ticket = open_ticket(owner, {
                "direction": direction, "topic": topic, "subject": subject, "body": body,
            }, demo_mode=True)
            if status != Ticket.Status.NEW:
                claim(ticket, consultant)
            if response:
                reply(ticket, consultant, {"body": response, "source": source})
            if status == Ticket.Status.CLOSED:
                update_status(ticket, consultant, status)

        Feedback.objects.get_or_create(
            text="Учебный пример. Хотелось бы видеть ссылку на перечень документов рядом с программой.",
            demo=True,
        )
        self.stdout.write(self.style.SUCCESS("Учебные учетные записи и обращения подготовлены."))
