from django.conf import settings

PUBLIC_LINKS = (
    ("home", "Главная"),
    ("programs", "Программы"),
    ("study-forms", "Формы обучения"),
    ("how-to-apply", "Как поступить"),
    ("documents", "Документы"),
    ("exams", "Вступительные испытания"),
    ("calendar", "Сроки"),
    ("tuition", "Стоимость"),
    ("faq", "Частые вопросы"),
    ("contacts", "Контакты"),
    ("feedback", "Обратная связь"),
)

WORKSPACES = {
    "applicant": (
        ("applicant-home", "Обзор"),
        ("my-tickets", "Мои обращения"),
        ("new-ticket", "Задать вопрос"),
        ("saved-guides", "Памятки"),
        ("profile", "Профиль"),
    ),
    "consultant": (
        ("staff-home", "Очередь"),
        ("staff-assigned", "Мои обращения"),
        ("staff-archive", "Архив"),
        ("staff-snippets", "Шаблоны ответов"),
        ("staff-profile", "Профиль"),
    ),
    "administrator": (
        ("manage-users", "Пользователи"),
        ("manage-programs", "Программы"),
        ("manage-guides", "Справочные материалы"),
        ("manage-sources", "Источники"),
        ("manage-journal", "Журнал изменений"),
    ),
}

def navigation(request):
    name = request.resolver_match.url_name if request.resolver_match else ""
    areas = {
        "/cabinet/": "applicant",
        "/staff/": "consultant",
        "/manage/": "administrator",
    }
    workspace = next((role for prefix, role in areas.items() if request.path.startswith(prefix)), "")
    return {
        "public_links": PUBLIC_LINKS,
        "work_links": WORKSPACES.get(workspace, ()),
        "workspace": workspace,
        "current_route": name,
        "app_author": settings.MUIV_AUTHOR,
        "demo_mode": settings.DEMO_MODE,
    }
