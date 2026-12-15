from django.contrib.auth.views import LogoutView
from django.urls import path

from admissions import views as admissions
from console import views as console
from consultation import accounts
from consultation import views as consultation
from muiv import pages
from muiv.health import health

handler403 = pages.forbidden
handler404 = pages.not_found
handler500 = pages.service_error

urlpatterns = [
    path("health/", health, name="health"),
    path("", admissions.home, name="home"),
    path("programs/", admissions.programs, name="programs"),
    path("programs/<str:code>/", admissions.program, name="program"),
    path("study-forms/", admissions.study_forms, name="study-forms"),
    path("how-to-apply/", admissions.how_to_apply, name="how-to-apply"),
    path("documents/", admissions.documents, name="documents"),
    path("exams/", admissions.exams, name="exams"),
    path("calendar/", admissions.calendar, name="calendar"),
    path("tuition/", admissions.tuition, name="tuition"),
    path("faq/", admissions.faq, name="faq"),
    path("contacts/", admissions.contacts, name="contacts"),
    path("feedback/", consultation.feedback, name="feedback"),
    path("sign-in/", accounts.SignIn.as_view(), name="login"),
    path("registration/", accounts.register, name="register"),
    path("sign-out/", LogoutView.as_view(), name="logout"),
    path("workspace/", accounts.cabinet_entry, name="cabinet-entry"),
    path("cabinet/", consultation.applicant_home, name="applicant-home"),
    path("cabinet/questions/", consultation.my_tickets, name="my-tickets"),
    path("cabinet/questions/new/", consultation.new_ticket, name="new-ticket"),
    path("cabinet/questions/<uuid:key>/", consultation.my_ticket, name="my-ticket"),
    path("cabinet/questions/<uuid:key>/answer.docx", consultation.my_download, name="my-download"),
    path("cabinet/guides/", consultation.saved_guides, name="saved-guides"),
    path("cabinet/profile/", consultation.profile, name="profile"),
    path("cabinet/assistant/", consultation.assistant, name="assistant"),
    path("staff/", consultation.staff_list, name="staff-home"),
    path("staff/assigned/", consultation.staff_list, {"scope": "assigned"}, name="staff-assigned"),
    path("staff/archive/", consultation.staff_list, {"scope": "archive"}, name="staff-archive"),
    path("staff/questions/<uuid:key>/", consultation.staff_ticket, name="staff-ticket"),
    path("staff/report.xlsx", consultation.staff_export, name="staff-export"),
    path("staff/snippets/", consultation.staff_snippets, name="staff-snippets"),
    path("staff/profile/", consultation.staff_profile, name="staff-profile"),
    path("manage/users/", console.users, name="manage-users"),
    path("manage/users/<int:pk>/", console.user_edit, name="manage-user-edit"),
    path("manage/programs/", console.section_list, {"section": "programs"}, name="manage-programs"),
    path("manage/guides/", console.section_list, {"section": "guides"}, name="manage-guides"),
    path("manage/sources/", console.section_list, {"section": "sources"}, name="manage-sources"),
    path("manage/journal/", console.journal, name="manage-journal"),
    path("manage/feedback/", console.feedback_list, name="manage-feedback"),
    path("manage/feedback/<int:pk>/review/", console.feedback_review, name="manage-feedback-review"),
    path("manage/<str:section>/new/", console.section_edit, name="manage-section-new"),
    path("manage/<str:section>/<int:pk>/", console.section_edit, name="manage-section-edit"),
]
