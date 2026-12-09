import uuid

from django.conf import settings
from django.db import models

from admissions.models import Direction, Source

class Membership(models.Model):
    class Role(models.TextChoices):
        APPLICANT = "applicant", "Абитуриент"
        CONSULTANT = "consultant", "Консультант"
        ADMINISTRATOR = "administrator", "Администратор"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="membership")
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.APPLICANT)
    demo = models.BooleanField(default=False)

class Topic(models.Model):
    label = models.CharField(max_length=120, unique=True)
    enabled = models.BooleanField(default=True)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "label"]

    def __str__(self):
        return self.label

class Ticket(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "Новый"
        ACTIVE = "active", "В работе"
        ANSWERED = "answered", "Есть ответ"
        CLOSED = "closed", "Закрыт"

    key = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="tickets")
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="assigned_tickets",
    )
    direction = models.ForeignKey(Direction, on_delete=models.PROTECT, null=True, blank=True)
    topic = models.ForeignKey(Topic, on_delete=models.PROTECT)
    subject = models.CharField(max_length=150)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    demo = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]
        indexes = [models.Index(fields=["assignee", "status", "-updated_at"])]

    @property
    def number(self):
        return f"{self.pk:04d}"

class Message(models.Model):
    class Kind(models.TextChoices):
        QUESTION = "question", "Абитуриент"
        REPLY = "reply", "Консультант"

    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="posts")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    body = models.TextField()
    kind = models.CharField(max_length=12, choices=Kind.choices)
    source = models.ForeignKey(Source, on_delete=models.PROTECT, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "pk"]

class StatusEvent(models.Model):
    ticket = models.ForeignKey(Ticket, on_delete=models.CASCADE, related_name="events")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    previous = models.CharField(max_length=12, choices=Ticket.Status.choices, blank=True)
    current = models.CharField(max_length=12, choices=Ticket.Status.choices)
    happened_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["happened_at", "pk"]

class ReplySnippet(models.Model):
    title = models.CharField(max_length=150)
    body = models.TextField()
    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "title"]

class Feedback(models.Model):
    class State(models.TextChoices):
        NEW = "new", "Новое"
        REVIEWED = "reviewed", "Просмотрено"

    text = models.TextField()
    contact = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=12, choices=State.choices, default=State.NEW)
    demo = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at", "-pk"]

class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=160)
    target = models.CharField(max_length=260)
    happened_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-happened_at", "-pk"]

class DailyCounter(models.Model):
    bucket = models.CharField(max_length=100)
    date = models.DateField()
    count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["bucket", "date"], name="daily_limit_bucket"),
        ]
