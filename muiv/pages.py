from django.shortcuts import render

def page(request, template, title, *, trail=(), status=None, **context):
    return render(request, template, {
        "title": title,
        "trail": trail,
        **context,
    }, status=status)

def not_found(request, exception):
    return page(request, "error.html", "Страница не найдена", status=404,
                description="Проверьте адрес или вернитесь к справочнику.")

def forbidden(request, exception):
    return page(request, "error.html", "Страница недоступна", status=403,
                description="Для этой страницы нужна учетная запись с подходящими правами.")

def service_error(request):
    return page(request, "error.html", "Страница временно недоступна", status=500,
                description="Попробуйте открыть ее еще раз немного позже.")

def csrf_failure(request, reason=""):
    return page(request, "error.html", "Форма устарела", status=403,
                description="Откройте страницу заново и повторите отправку.")
