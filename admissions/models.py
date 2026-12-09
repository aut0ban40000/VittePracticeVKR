from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.db import models

def university_url(value):
    parsed = urlsplit(value)
    if (parsed.scheme != "https" or parsed.username or parsed.password
            or not parsed.hostname
            or not (parsed.hostname == "muiv.ru" or parsed.hostname.endswith(".muiv.ru"))):
        raise ValidationError("Укажите ссылку HTTPS на официальный сайт МУИВ.")

class Source(models.Model):
    key = models.SlugField("Обозначение", max_length=80, unique=True)
    title = models.CharField("Название", max_length=260)
    url = models.URLField("Ссылка", max_length=500)
    checked_on = models.DateField("Дата проверки")
    status = models.CharField("Состояние", max_length=100)
    note = models.TextField("Примечание", blank=True)
    official = models.BooleanField("Официальный источник", default=False)
    confirmed = models.BooleanField("Содержание сверено", default=False)

    class Meta:
        ordering = ["title"]

    def clean(self):
        super().clean()
        if self.official:
            university_url(self.url)
        if self.confirmed and not self.official:
            raise ValidationError({"confirmed": "Справочные сведения подтверждаются официальным источником."})

    def __str__(self):
        return self.title

class Direction(models.Model):
    class Level(models.TextChoices):
        BACHELOR = "Бакалавриат", "Бакалавриат"
        SPECIALIST = "Специалитет", "Специалитет"

    code = models.CharField("Код направления", max_length=12, unique=True)
    title = models.CharField("Название", max_length=220)
    level = models.CharField("Уровень", choices=Level.choices, max_length=25)
    campus = models.CharField("Площадка", max_length=55, default="Москва")
    source = models.ForeignKey(Source, verbose_name="Официальная карточка", on_delete=models.PROTECT)
    published = models.BooleanField("Показывать в каталоге", default=True)

    class Meta:
        ordering = ["title", "code"]

    def __str__(self):
        return f"{self.code} {self.title}"

class Profile(models.Model):
    key = models.SlugField(max_length=90, unique=True)
    direction = models.ForeignKey(Direction, related_name="profiles", on_delete=models.CASCADE)
    title = models.CharField(max_length=230)
    forms = models.CharField(max_length=260, blank=True)
    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    details_source = models.ForeignKey(
        Source, related_name="+", on_delete=models.PROTECT, null=True, blank=True,
    )
    forms_source = models.ForeignKey(
        Source, related_name="+", on_delete=models.PROTECT, null=True, blank=True,
    )

    class Meta:
        ordering = ["title"]

    @property
    def study_forms(self):
        return [form.strip() for form in self.forms.split("|") if form.strip()]

    def __str__(self):
        return self.title

class Campaign(models.Model):
    label = models.CharField(max_length=9, unique=True)
    checked_on = models.DateField()
    archived = models.BooleanField(default=True)

    class Meta:
        ordering = ["-label"]

    def __str__(self):
        return self.label

class Tuition(models.Model):
    key = models.SlugField(max_length=80, unique=True)
    direction = models.ForeignKey(Direction, on_delete=models.CASCADE, related_name="tuition")
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT)
    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    campus = models.CharField(max_length=55)
    course = models.PositiveSmallIntegerField()
    form = models.CharField(max_length=80)
    method = models.CharField(max_length=85)
    prior_education = models.CharField(max_length=120)
    duration_months = models.PositiveSmallIntegerField()
    semesters = models.CharField(max_length=25)
    price_per_semester = models.PositiveIntegerField()
    source_locator = models.CharField(max_length=150)

    class Meta:
        ordering = ["direction__title", "form", "method", "prior_education"]
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "direction", "campus", "course", "form", "method", "prior_education", "semesters"],
                name="unique_tuition_scope",
            ),
        ]

class Milestone(models.Model):
    key = models.SlugField(max_length=80, unique=True)
    campaign = models.ForeignKey(Campaign, on_delete=models.PROTECT)
    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    event = models.CharField(max_length=300)
    date = models.DateField()
    time = models.TimeField(blank=True, null=True)
    detail = models.CharField(max_length=220)
    timezone = models.CharField(max_length=50)

    class Meta:
        ordering = ["date", "time", "event"]

class GuideEntry(models.Model):
    class Kind(models.TextChoices):
        DOCUMENT = "document", "Документы"
        CHANNEL = "channel", "Способы подачи"
        STEP = "step", "Этапы"
        CONTACT = "contact", "Контакты"

    key = models.SlugField(max_length=85)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    title = models.CharField(max_length=260)
    value = models.TextField()
    note = models.TextField(blank=True)
    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["kind", "key"], name="unique_guide_entry"),
        ]

class FAQ(models.Model):
    key = models.SlugField(max_length=80, unique=True)
    question = models.CharField(max_length=260)
    answer = models.TextField()
    source = models.ForeignKey(Source, on_delete=models.PROTECT)
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["position", "pk"]
