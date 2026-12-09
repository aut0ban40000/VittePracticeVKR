from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from consultation.models import Membership

def user_role(user):
    if user.is_authenticated:
        return getattr(getattr(user, "membership", None), "role", "")
    return ""

def role_required(role):
    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if user_role(request.user) != role:
                raise PermissionDenied
            return view(request, *args, **kwargs)
        return wrapper
    return decorator

applicant_only = role_required(Membership.Role.APPLICANT)
consultant_only = role_required(Membership.Role.CONSULTANT)
administrator_only = role_required(Membership.Role.ADMINISTRATOR)
