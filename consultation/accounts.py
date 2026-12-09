from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.shortcuts import redirect
from django.views.decorators.http import require_http_methods, require_safe

from consultation.access import user_role
from consultation.forms import LoginForm, RegisterForm
from consultation.models import Membership
from consultation.workflow import consume_daily
from muiv.pages import page

class SignIn(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True
    extra_context = {"title": "Вход"}

    def post(self, request, *args, **kwargs):
        if not request.session.session_key:
            request.session.create()
        bucket = "login:" + request.session.session_key
        if not consume_daily(bucket, 35):
            form = self.get_form()
            form.add_error(None, "Слишком много попыток. Попробуйте позже.")
            return self.form_invalid(form)
        return super().post(request, *args, **kwargs)

@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("cabinet-entry")
    form = RegisterForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        if not request.session.session_key:
            request.session.create()
        if not consume_daily("register:" + request.session.session_key, 4):
            form.add_error(None, "Слишком много регистраций. Попробуйте позже.")
            return page(request, "accounts/register.html", "Создать учетную запись", form=form)
        try:
            with transaction.atomic():
                user = form.save()
                Membership.objects.create(user=user, demo=settings.DEMO_MODE)
        except IntegrityError:
            form.add_error("username", "Это имя уже занято. Выберите другое.")
        else:
            login(request, user)
            messages.success(request, "Учетная запись создана.")
            return redirect("cabinet-entry")
    return page(request, "accounts/register.html", "Создать учетную запись", form=form)

@require_safe
@login_required
def cabinet_entry(request):
    routes = {
        Membership.Role.APPLICANT: "applicant-home",
        Membership.Role.CONSULTANT: "staff-home",
        Membership.Role.ADMINISTRATOR: "manage-users",
    }
    target = routes.get(user_role(request.user))
    if not target:
        raise PermissionDenied
    return redirect(target)
