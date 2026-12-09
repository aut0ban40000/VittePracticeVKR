from dataclasses import dataclass

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from admissions.models import Direction, GuideEntry, Source
from console.forms import DirectionForm, GuideForm, SourceForm, UserEditForm
from consultation.access import administrator_only
from consultation.models import AuditEvent, Feedback, Membership, Ticket
from muiv.pages import page

User = get_user_model()
TRAIL = (("manage-users", "Управление"),)

@dataclass(frozen=True)
class Section:
    title: str
    model: type
    form: type
    route: str
    new_label: str
    singular: str

SECTIONS = {
    "programs": Section("Программы", Direction, DirectionForm, "manage-programs",
                        "Добавить направление", "Направление"),
    "sources": Section("Источники", Source, SourceForm, "manage-sources",
                       "Добавить источник", "Источник"),
    "guides": Section("Справочные материалы", GuideEntry, GuideForm, "manage-guides",
                      "Добавить материал", "Справочный материал"),
}

def log(request, action, target):
    AuditEvent.objects.create(actor=request.user, action=action, target=str(target)[:260])

@require_safe
@administrator_only
def users(request):
    queryset = User.objects.select_related("membership").order_by("username")
    accounts = Paginator(queryset, 18).get_page(request.GET.get("page"))
    return page(request, "console/users.html", "Пользователи", trail=TRAIL, accounts=accounts)

@require_http_methods(["GET", "POST"])
@administrator_only
def user_edit(request, pk):
    account = get_object_or_404(User.objects.select_related("membership"), pk=pk)
    membership = getattr(account, "membership", None)
    if not membership:
        raise PermissionDenied
    form = UserEditForm(request.POST if request.method == "POST" else None, initial={
        "first_name": account.first_name, "role": membership.role, "active": account.is_active,
    })
    if request.method == "POST" and form.is_valid():
        values = form.cleaned_data
        with transaction.atomic():
            locked = {
                user.pk: user for user in User.objects.select_for_update().filter(
                    pk__in=[request.user.pk, account.pk],
                ).order_by("pk")
            }
            actor = locked[request.user.pk]
            target = locked[account.pk]
            if not actor.is_active or actor.membership.role != Membership.Role.ADMINISTRATOR:
                raise PermissionDenied
            target_role = target.membership
            protected = account.pk == request.user.pk or target_role.role == Membership.Role.ADMINISTRATOR
            if protected and (values["role"] != target_role.role or values["active"] != target.is_active):
                form.add_error(None, "Роль и доступ администратора изменяются владельцем стенда.")
            elif (values["role"] != Membership.Role.CONSULTANT or not values["active"]) and (
                Ticket.objects.filter(assignee=target).exclude(status=Ticket.Status.CLOSED).exists()
            ):
                form.add_error(None, "У консультанта есть открытые обращения. Сначала завершите их обработку.")
            else:
                target.first_name = values["first_name"]
                target.is_active = values["active"]
                target.save(update_fields=["first_name", "is_active"])
                target_role.role = values["role"]
                target_role.save(update_fields=["role"])
                log(request, "Изменена учетная запись", account.username)
                messages.success(request, "Изменения сохранены.")
                return redirect("manage-users")
    return page(request, "console/edit.html", "Учетная запись",
                outline=account.username, form=form, trail=(*TRAIL, ("manage-users", "Пользователи")),
                back="manage-users")

@require_safe
@administrator_only
def section_list(request, section):
    spec = SECTIONS[section]
    term = request.GET.get("q", "").strip()[:100]
    queryset = spec.model.objects.all()
    if section in {"programs", "guides"}:
        queryset = queryset.select_related("source")
    if term:
        needle = term.casefold().replace("ё", "е")
        selected = [
            obj.pk for obj in queryset
            if needle in f"{getattr(obj, 'code', '')} {obj.title}".casefold().replace("ё", "е")
        ]
        queryset = queryset.filter(pk__in=selected)
    entries = Paginator(queryset, 16).get_page(request.GET.get("page"))
    return page(request, "console/catalog.html", spec.title, trail=TRAIL, spec=spec,
                entries=entries, section=section, term=term)

@require_http_methods(["GET", "POST"])
@administrator_only
def section_edit(request, section, pk=None):
    if section not in SECTIONS:
        raise Http404
    spec = SECTIONS[section]
    instance = get_object_or_404(spec.model, pk=pk) if pk is not None else None
    form = spec.form(request.POST if request.method == "POST" else None, instance=instance)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                obj = form.save()
                log(request, f"{'Изменен' if pk else 'Добавлен'} раздел «{spec.singular}»", obj.title)
        except IntegrityError:
            form.add_error(None, "Запись с таким обозначением уже существует.")
        else:
            messages.success(request, "Запись сохранена.")
            return redirect(spec.route)
    title = spec.singular if instance else spec.new_label
    return page(request, "console/edit.html", title, form=form,
                outline=instance.title if instance else "",
                trail=(*TRAIL, (spec.route, spec.title)), back=spec.route)

@require_safe
@administrator_only
def journal(request):
    entries = Paginator(AuditEvent.objects.select_related("actor"), 20).get_page(request.GET.get("page"))
    return page(request, "console/journal.html", "Журнал изменений", trail=TRAIL, entries=entries)

@require_safe
@administrator_only
def feedback_list(request):
    entries = Paginator(Feedback.objects.all(), 15).get_page(request.GET.get("page"))
    return page(request, "console/feedback.html", "Отзывы о справочнике",
                trail=(*TRAIL, ("manage-journal", "Журнал изменений")), entries=entries)

@require_POST
@administrator_only
def feedback_review(request, pk):
    with transaction.atomic():
        item = get_object_or_404(Feedback, pk=pk)
        if Feedback.objects.filter(pk=item.pk, status=Feedback.State.NEW).update(status=Feedback.State.REVIEWED):
            log(request, "Отзыв просмотрен", f"Отзыв № {item.pk}")
    messages.success(request, "Отзыв отмечен просмотренным.")
    return redirect("manage-feedback")
