from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Case, IntegerField, Value, When
from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from admissions.models import Direction, GuideEntry, Source
from consultation import workflow
from consultation.access import applicant_only, consultant_only
from consultation.assistant import Answer, answer_question
from consultation.exports import export_answer, export_queue
from consultation.forms import (
    AssistantForm, FeedbackForm, FollowUpForm, ProfileForm, ReplyForm, StatusForm,
    TicketFilter, TicketForm,
)
from consultation.models import Feedback, Message, ReplySnippet, Ticket
from muiv.pages import page

APPLICANT = (("applicant-home", "Личный кабинет"),)
STAFF = (("staff-home", "Очередь"),)

def ticket_queryset():
    return Ticket.objects.select_related("direction", "topic", "owner", "assignee")

def selected_direction(request):
    code = request.GET.get("program", "")
    return Direction.objects.filter(published=True, code=code).first()

def feedback_key(request):
    if not request.session.session_key:
        request.session.create()
    return f"feedback:{request.session.session_key}"

@require_http_methods(["GET", "POST"])
def feedback(request):
    form = FeedbackForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        if workflow.consume_daily(feedback_key(request), 6):
            Feedback.objects.create(**form.cleaned_data, demo=settings.DEMO_MODE)
            messages.success(request, "Спасибо. Отзыв получен.")
            return redirect("feedback")
        form.add_error(None, "Достигнут лимит отправки за день. Попробуйте завтра.")
    return page(request, "public/feedback.html", "Обратная связь", form=form)

@require_safe
@applicant_only
def applicant_home(request):
    own = ticket_queryset().filter(owner=request.user)
    return page(request, "consultation/applicant_home.html", "Личный кабинет",
                recent=own[:4], total=own.count(), answered=own.filter(status=Ticket.Status.ANSWERED).count())

@require_safe
@applicant_only
def my_tickets(request):
    queryset = ticket_queryset().filter(owner=request.user)
    tickets = Paginator(queryset, 12).get_page(request.GET.get("page"))
    return page(request, "consultation/my_tickets.html", "Мои обращения", trail=APPLICANT, tickets=tickets)

@require_http_methods(["GET", "POST"])
@applicant_only
def new_ticket(request):
    initial = {"direction": selected_direction(request)}
    form = TicketForm(request.POST if request.method == "POST" else None, initial=initial)
    if request.method == "POST" and form.is_valid():
        ticket = workflow.open_ticket(request.user, form.cleaned_data, settings.DEMO_MODE)
        messages.success(request, "Вопрос отправлен. Ответ появится в этом обращении.")
        return redirect("my-ticket", key=ticket.key)
    return page(request, "consultation/new_ticket.html", "Задать вопрос консультанту", trail=APPLICANT, form=form)

@require_http_methods(["GET", "POST"])
@applicant_only
def my_ticket(request, key):
    ticket = get_object_or_404(ticket_queryset(), key=key, owner=request.user)
    form = FollowUpForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            workflow.follow_up(ticket, request.user, form.cleaned_data["body"])
        except workflow.WorkflowConflict as exc:
            form.add_error(None, str(exc))
            ticket.refresh_from_db()
        else:
            messages.success(request, "Сообщение отправлено.")
            return redirect("my-ticket", key=ticket.key)
    posts = list(ticket.posts.select_related("source"))
    return page(request, "consultation/my_ticket.html", ticket.subject,
                trail=(*APPLICANT, ("my-tickets", "Мои обращения")), ticket=ticket,
                posts=posts, form=form, has_reply=any(post.kind == Message.Kind.REPLY for post in posts))

@require_safe
@applicant_only
def my_download(request, key):
    ticket = get_object_or_404(ticket_queryset(), key=key, owner=request.user)
    posts = list(ticket.posts.select_related("source"))
    if not any(post.kind == Message.Kind.REPLY for post in posts):
        raise Http404
    return export_answer(ticket, posts)

@require_safe
@applicant_only
def saved_guides(request):
    entries = GuideEntry.objects.filter(kind=GuideEntry.Kind.DOCUMENT, source__confirmed=True)
    source = Source.objects.filter(key="commission", official=True).first()
    return page(request, "consultation/guides.html", "Памятки", trail=APPLICANT, entries=entries, source=source)

def edit_profile(request, trail):
    form = ProfileForm(request.POST if request.method == "POST" else None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Имя сохранено.")
        return redirect(request.resolver_match.url_name)
    return page(request, "accounts/profile.html", "Профиль", form=form, trail=trail)

@require_http_methods(["GET", "POST"])
@applicant_only
def profile(request):
    return edit_profile(request, APPLICANT)

@require_http_methods(["GET", "POST"])
@applicant_only
def assistant(request):
    form = AssistantForm(request.POST if request.method == "POST" else None,
                         initial={"direction": selected_direction(request)})
    result = None
    if request.method == "POST" and form.is_valid():
        if workflow.consume_daily(f"assistant:{request.user.pk}", settings.ASSISTANT_DAILY_LIMIT):
            info = form.cleaned_data
            result = answer_question(info["body"], info["direction"], info["study_form"], info["campaign"])
        else:
            result = Answer("limited", "Лимит вопросов помощнику на сегодня достигнут. "
                                       "Вы можете отправить вопрос консультанту.")
    direction = form.cleaned_data.get("direction") if result else selected_direction(request)
    return page(request, "consultation/assistant.html", "Помощник абитуриента",
                trail=APPLICANT, form=form, result=result, direction=direction)

def staff_query(request, scope):
    queryset = ticket_queryset()
    if scope == "assigned":
        queryset = queryset.filter(assignee=request.user).exclude(status=Ticket.Status.CLOSED)
    elif scope == "archive":
        queryset = queryset.filter(status=Ticket.Status.CLOSED)
    else:
        queryset = queryset.exclude(status=Ticket.Status.CLOSED).annotate(priority=Case(
            When(status=Ticket.Status.NEW, then=Value(0)),
            When(status=Ticket.Status.ACTIVE, then=Value(1)),
            default=Value(2), output_field=IntegerField(),
        )).order_by("priority", "-updated_at", "-pk")
    form = TicketFilter(request.GET or None)
    if form.is_valid():
        if status := form.cleaned_data["status"]:
            queryset = queryset.filter(status=status)
        if query := form.cleaned_data["q"]:
            needle = query.casefold().replace("ё", "е").lstrip("#№ ")
            if needle:
                candidate_ids = [
                    pk for pk, subject, topic in queryset.values_list("pk", "subject", "topic__label")
                    if (needle.isdecimal() and int(needle) == pk)
                    or needle in f"{subject} {topic}".casefold().replace("ё", "е")
                ]
                queryset = queryset.filter(pk__in=candidate_ids)
            else:
                queryset = queryset.none()
    return form, queryset

@require_safe
@consultant_only
def staff_list(request, scope="queue"):
    titles = {"queue": "Очередь обращений", "assigned": "Мои обращения", "archive": "Архив"}
    form, queryset = staff_query(request, scope)
    tickets = Paginator(queryset, 14).get_page(request.GET.get("page"))
    return page(request, "consultation/staff_list.html", titles[scope],
                trail=() if scope == "queue" else STAFF, tickets=tickets, form=form, scope=scope)

@require_safe
@consultant_only
def staff_export(request):
    scope = request.GET.get("scope", "queue")
    if scope not in {"queue", "assigned", "archive"}:
        raise Http404
    form, queryset = staff_query(request, scope)
    if form.is_bound and not form.is_valid():
        return HttpResponseBadRequest("Проверьте фильтры перед выгрузкой.")
    return export_queue(queryset)

@require_http_methods(["GET", "POST"])
@consultant_only
def staff_ticket(request, key):
    ticket = get_object_or_404(ticket_queryset(), key=key)
    action = request.POST.get("action")
    options = workflow.available_transitions(ticket)
    reply_form = ReplyForm(request.POST if action == "reply" else None)
    status_form = StatusForm(request.POST if action == "status" else None, options=options)
    if request.method == "POST":
        try:
            if action == "claim":
                workflow.claim(ticket, request.user)
                messages.success(request, "Обращение принято в работу.")
                return redirect("staff-ticket", key=key)
            if action in {"reply", "status"} and ticket.assignee_id != request.user.pk:
                raise PermissionDenied
            if action == "reply" and reply_form.is_valid():
                workflow.reply(ticket, request.user, reply_form.cleaned_data)
                messages.success(request, "Ответ отправлен в кабинет абитуриента.")
                return redirect("staff-ticket", key=key)
            if action == "status" and status_form.is_valid():
                workflow.update_status(ticket, request.user, status_form.cleaned_data["status"])
                messages.success(request, "Статус обновлен.")
                return redirect("staff-ticket", key=key)
        except workflow.WorkflowConflict as exc:
            messages.error(request, str(exc))
            return redirect("staff-ticket", key=key)
    neighbors = ticket_queryset().exclude(pk=ticket.pk).exclude(status=Ticket.Status.CLOSED)[:5]
    return page(request, "consultation/staff_ticket.html", f"Обращение № {ticket.number}",
                trail=STAFF, ticket=ticket, neighbors=neighbors,
                posts=ticket.posts.select_related("source"), events=ticket.events.select_related("actor"),
                reply_form=reply_form, status_form=status_form,
                can_change=ticket.assignee_id == request.user.pk, can_reply=ticket.status != Ticket.Status.CLOSED,
                can_claim=ticket.assignee_id is None and ticket.status != Ticket.Status.CLOSED, options=options)

@require_safe
@consultant_only
def staff_snippets(request):
    return page(request, "consultation/snippets.html", "Шаблоны ответов", trail=STAFF,
                entries=ReplySnippet.objects.select_related("source"))

@require_http_methods(["GET", "POST"])
@consultant_only
def staff_profile(request):
    return edit_profile(request, STAFF)
