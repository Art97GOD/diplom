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
    path("topics/<int:pk>/", views.TopicDetailView.as_view(), name="topic_detail"),
    path("topics/<int:pk>/edit/", views.TopicUpdateView.as_view(), name="topic_edit"),

    path("stages/<int:pk>/edit/", views.work_stage_edit, name="workstage_edit"),

    path("notifications/", views.notifications_list, name="notifications"),
    path("notifications/read/", views.notifications_mark_read, name="notifications_read"),
]
