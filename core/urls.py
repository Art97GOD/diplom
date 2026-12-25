from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("register/", views.register, name="register"),
    path("onboarding/", views.onboarding, name="onboarding"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("", views.dashboard, name="dashboard"),

    path("topics/", views.TopicListView.as_view(), name="topic_list"),
    path("topics/create/", views.TopicCreateView.as_view(), name="topic_create"),
    path("topics/propose/", views.topic_propose, name="topic_propose"),
    path("topics/<int:pk>/review/", views.topic_review, name="topic_review"),
    path("topics/<int:pk>/", views.TopicDetailView.as_view(), name="topic_detail"),
    path("topics/<int:pk>/edit/", views.TopicUpdateView.as_view(), name="topic_edit"),
    path("topics/<int:pk>/admission/", views.defense_admission, name="defense_admission"),
    path("topics/<int:pk>/transfer/", views.topic_transfer, name="topic_transfer"),
    path("topics/<int:topic_pk>/plan/import/", views.plan_import, name="plan_import"),
    path("topics/<int:topic_pk>/milestones/add/", views.milestone_create, name="milestone_create"),
    path("topics/<int:topic_pk>/bulk-shift/", views.bulk_shift_stages, name="bulk_shift_stages"),
    path("topics/<int:topic_pk>/add-stage/", views.stage_add_to_topic, name="stage_add_to_topic"),

    path("stages/<int:pk>/edit/", views.work_stage_edit, name="workstage_edit"),
    path("stages/<int:pk>/delete/", views.workstage_delete, name="workstage_delete"),
    path("materials/<int:pk>/review/", views.material_review, name="material_review"),
    path("milestones/<int:pk>/edit/", views.milestone_update, name="milestone_update"),
    path("milestones/<int:pk>/delete/", views.milestone_delete, name="milestone_delete"),

    path("calendar/", views.calendar_view, name="calendar"),
    path("calendar/export/ics/", views.export_calendar_ics, name="export_ics"),
    path("control/", views.control_center, name="control_center"),
    path("control/bulk/", views.control_bulk_action, name="control_bulk"),
    path("reports/", views.reports_view, name="reports"),
    path("reports/export/xlsx/", views.export_topics_xlsx, name="export_xlsx"),
    path("reports/export/print/", views.export_report_pdf, name="report_print"),
    path("reports/export/pdf/", views.export_report_pdf_file, name="export_pdf"),
    path("schedule/", views.schedule_view, name="schedule"),
    path("schedule/export/ics/", views.schedule_export_ics, name="schedule_export_ics"),
    path("schedule/export/xlsx/", views.schedule_export_xlsx, name="schedule_export_xlsx"),

    path("notifications/", views.notifications_list, name="notifications"),
    path("notifications/read/", views.notifications_mark_read, name="notifications_read"),
    path("notifications/generate/", views.notifications_generate, name="notifications_generate"),
    path("settings/reminders/", views.reminder_settings_view, name="reminder_settings"),
    path("activity/", views.activity_log_view, name="activity_log"),
    path("profile/", views.profile_view, name="profile"),
]
