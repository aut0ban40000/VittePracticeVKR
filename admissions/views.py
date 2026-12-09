from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_safe

from admissions.forms import CalendarFilter, CatalogFilter, TuitionFilter
from admissions.models import Direction, FAQ, GuideEntry, Milestone, Source, Tuition
from muiv.pages import page

def official_entries(kind):
    return GuideEntry.objects.filter(
        kind=kind, source__official=True, source__confirmed=True,
    ).select_related("source")

def sources(*keys):
    found = Source.objects.filter(key__in=keys, official=True).in_bulk(field_name="key")
    return [found[key] for key in keys if key in found]

@require_safe
def home(request):
    featured = list(Direction.objects.filter(
        published=True, code__in=["38.03.05", "09.03.03", "38.05.02"],
    ))
    return page(request, "public/home.html", "Главная", featured=featured)

@require_safe
def programs(request):
    form = CatalogFilter(request.GET or None)
    entries = list(Direction.objects.filter(published=True).prefetch_related("profiles"))
    if form.is_valid():
        query = form.cleaned_data["q"].casefold().replace("ё", "е")
        level = form.cleaned_data["level"]
        entries = [
            direction for direction in entries
            if (not level or direction.level == level)
            and query in " ".join([
                direction.code, direction.title, *(item.title for item in direction.profiles.all()),
            ]).casefold().replace("ё", "е")
        ]
    return page(request, "public/programs.html", "Программы", form=form, entries=entries)

@require_safe
def program(request, code):
    direction = get_object_or_404(
        Direction.objects.filter(published=True).select_related("source").prefetch_related(
            "profiles__details_source", "profiles__forms_source",
        ), code=code,
    )
    profiles = list(direction.profiles.all())
    selected = None
    if profile_key := request.GET.get("profile"):
        selected = get_object_or_404(direction.profiles, key=profile_key)
    return page(request, "public/program.html", selected.title if selected else direction.title,
                trail=(("programs", "Программы"),), direction=direction, profiles=profiles,
                selected=selected, entries=official_entries(GuideEntry.Kind.DOCUMENT),
                docs_source=next(iter(sources("commission")), None))

@require_safe
def study_forms(request):
    profiles = Direction.objects.filter(
        published=True, profiles__forms_source__official=True,
    ).prefetch_related("profiles__forms_source").distinct()
    return page(request, "public/forms.html", "Формы обучения", directions=profiles,
                references=sources("applicants"))

@require_safe
def how_to_apply(request):
    return page(request, "public/how_to_apply.html", "Как поступить",
                steps=official_entries(GuideEntry.Kind.STEP),
                channels=official_entries(GuideEntry.Kind.CHANNEL),
                references=sources("roadmap", "rules", "commission"))

@require_safe
def documents(request):
    return page(request, "public/documents.html", "Документы",
                entries=official_entries(GuideEntry.Kind.DOCUMENT),
                references=sources("commission", "rules"))

@require_safe
def exams(request):
    return page(request, "public/exams.html", "Вступительные испытания",
                references=sources("exam_list", "exam_scores", "rules"))

@require_safe
def calendar(request):
    form = CalendarFilter(request.GET or None)
    campaign = None
    events = ()
    if form.is_valid():
        campaign = form.cleaned_data["campaign"]
        events = Milestone.objects.filter(
            campaign=campaign, source__official=True, source__confirmed=True,
        ).select_related("source")
    return page(request, "public/calendar.html", "Сроки", form=form,
                campaign=campaign, events=events, references=sources("rules", "roadmap"))

@require_safe
def tuition(request):
    conditions = {"direction": request.GET.get("direction", "")}
    entries = ()
    campaign = None
    bound = any(key in request.GET for key in ("campaign", "form"))
    form = TuitionFilter(request.GET if bound else None, initial=conditions)
    if form.is_valid():
        clean = form.cleaned_data
        campaign = clean["campaign"]
        direction = clean["direction"]
        entries = Tuition.objects.filter(
            campaign=campaign, direction=direction, campus=direction.campus,
            form=clean["form"], source__official=True, source__confirmed=True,
        ).select_related("source", "direction")
    return page(request, "public/tuition.html", "Стоимость", form=form,
                campaign=campaign, entries=entries, references=sources("price_page", "order_89_annex_1"))

@require_safe
def faq(request):
    entries = FAQ.objects.filter(source__official=True, source__confirmed=True).select_related("source")
    return page(request, "public/faq.html", "Частые вопросы", entries=entries,
                references=sources("commission", "rules"))

@require_safe
def contacts(request):
    group = official_entries(GuideEntry.Kind.CONTACT)
    priority = {"admission_office", "admission_email", "admission_phone", "admission_schedule", "personal_appointment"}
    return page(request, "public/contacts.html", "Контакты",
                commission=[item for item in group if item.key in priority],
                university=[item for item in group if item.key not in priority], references=sources("commission"))
