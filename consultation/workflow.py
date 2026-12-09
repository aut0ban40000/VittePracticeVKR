from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from consultation.models import DailyCounter, Membership, Message, StatusEvent, Ticket

class WorkflowConflict(Exception):
    pass

def record_change(ticket, actor, previous):
    if previous != ticket.status:
        StatusEvent.objects.create(ticket=ticket, actor=actor, previous=previous, current=ticket.status)

@transaction.atomic
def open_ticket(user, fields, demo_mode):
    ticket = Ticket.objects.create(
        owner=user, direction=fields["direction"], topic=fields["topic"], subject=fields["subject"],
        demo=demo_mode or user.membership.demo,
    )
    Message.objects.create(ticket=ticket, author=user, kind=Message.Kind.QUESTION, body=fields["body"])
    record_change(ticket, user, "")
    return ticket

def locked(ticket, actor, role):
    user = get_user_model().objects.select_for_update().get(pk=actor.pk)
    if not user.is_active or not Membership.objects.filter(user=user, role=role).exists():
        raise PermissionDenied
    return Ticket.objects.select_for_update().get(pk=ticket.pk)

@transaction.atomic
def claim(ticket, actor):
    ticket = locked(ticket, actor, Membership.Role.CONSULTANT)
    if ticket.status == Ticket.Status.CLOSED:
        raise WorkflowConflict("Обращение уже закрыто.")
    count = Ticket.objects.filter(pk=ticket.pk, assignee__isnull=True).update(
        assignee=actor, status=Ticket.Status.ACTIVE, updated_at=timezone.now(),
    )
    if count != 1:
        if ticket.assignee_id == actor.pk:
            return
        raise WorkflowConflict("Обращение уже взял другой консультант.")
    previous = ticket.status
    ticket.status = Ticket.Status.ACTIVE
    record_change(ticket, actor, previous)

def available_transitions(ticket):
    if ticket.status == Ticket.Status.ACTIVE:
        return (Ticket.Status.CLOSED,)
    if ticket.status == Ticket.Status.ANSWERED:
        return (Ticket.Status.ACTIVE, Ticket.Status.CLOSED)
    if ticket.status == Ticket.Status.CLOSED:
        return (Ticket.Status.ACTIVE,)
    return ()

@transaction.atomic
def update_status(ticket, actor, new_status):
    ticket = locked(ticket, actor, Membership.Role.CONSULTANT)
    if ticket.assignee_id != actor.pk:
        raise PermissionDenied
    if new_status not in available_transitions(ticket):
        raise WorkflowConflict("Статус изменился. Обновите страницу и повторите действие.")
    previous = ticket.status
    ticket.status = new_status
    ticket.save(update_fields=["status", "updated_at"])
    record_change(ticket, actor, previous)

@transaction.atomic
def reply(ticket, actor, fields):
    ticket = locked(ticket, actor, Membership.Role.CONSULTANT)
    if ticket.assignee_id != actor.pk:
        raise PermissionDenied
    if ticket.status == Ticket.Status.CLOSED:
        raise WorkflowConflict("Сначала переведите обращение в работу.")
    Message.objects.create(
        ticket=ticket, author=actor, body=fields["body"], source=fields["source"], kind=Message.Kind.REPLY,
    )
    previous = ticket.status
    ticket.status = Ticket.Status.ANSWERED
    ticket.save(update_fields=["status", "updated_at"])
    record_change(ticket, actor, previous)

@transaction.atomic
def follow_up(ticket, user, body):
    ticket = locked(ticket, user, Membership.Role.APPLICANT)
    if ticket.owner_id != user.pk:
        raise PermissionDenied
    if ticket.status == Ticket.Status.CLOSED:
        raise WorkflowConflict("Обращение закрыто. Создайте новое, если вопрос еще актуален.")
    Message.objects.create(ticket=ticket, author=user, body=body, kind=Message.Kind.QUESTION)
    previous = ticket.status
    ticket.status = Ticket.Status.ACTIVE if ticket.assignee_id else Ticket.Status.NEW
    ticket.save(update_fields=["status", "updated_at"])
    record_change(ticket, user, previous)

def consume_daily(bucket, limit):
    date = timezone.localdate()
    counter, _ = DailyCounter.objects.get_or_create(bucket=bucket, date=date)
    return bool(DailyCounter.objects.filter(pk=counter.pk, count__lt=limit).update(count=F("count") + 1))
