from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .forms import LoginForm, MaterialForm, RegisterForm, StageCommentForm, TopicForm, WorkStageForm
from .models import (
    ActivityLog,
    Material,
    Notification,
    Role,
    Stage,
    StageComment,
    StageStatus,
    Topic,
    WorkStage,
)


def role_required(*codes):
    def decorator(view_func):
        @login_required
        def _wrapped(request, *args, **kwargs):
            if request.user.is_superuser or request.user.role_code in codes:
                return view_func(request, *args, **kwargs)
            messages.error(request, "Недостаточно прав для доступа к этому разделу.")
            return redirect("dashboard")
        return _wrapped
    return decorator


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    allowed_roles = ()

    def test_func(self):
        user = self.request.user
        return user.is_superuser or user.role_code in self.allowed_roles

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            messages.error(self.request, "Недостаточно прав.")
            return redirect("dashboard")
        return super().handle_no_permission()


class LoginView(auth_views.LoginView):
    template_name = "core/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        if not self.request.user.onboarding_completed:
            return reverse("onboarding")
        return super().get_success_url()


class LogoutView(auth_views.LogoutView):
    next_page = "login"


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            from django.contrib.auth import login
            login(request, user)
            log_action(user, "register", "User", user.id, f"Регистрация: {user.username}")
            messages.success(request, "Аккаунт создан. Добро пожаловать! Пройдите короткое обучение.")
            return redirect("onboarding")
    else:
        form = RegisterForm()
    return render(request, "core/register.html", {"form": form})


@login_required
def onboarding(request):
    if request.method == "POST":
        request.user.onboarding_completed = True
        request.user.save(update_fields=["onboarding_completed"])
        messages.success(request, "Обучение завершено. Можно работать в системе.")
        return redirect("dashboard")

    role = request.user.role_code
    steps_common = [
        {"title": "Что это за система", "text": "Это система сопровождения ВКР: здесь ведутся темы выпускных квалификационных работ, этапы, сроки, замечания руководителя и материалы."},
        {"title": "Навигация", "text": "Используйте меню сверху: «Дашборд» — главная страница, «Темы ВКР» — список тем (для руководителя/администратора), «Уведомления» — напоминания о дедлайнах."},
        {"title": "Как устроен контроль сроков", "text": "У каждого этапа есть плановая дата, фактическая дата и статус. Если плановая дата прошла, а фактическая не указана, этап помечается как просроченный."},
    ]
    role_steps = {
        "student": [
            {"title": "Ваш личный кабинет", "text": "На дашборде вы видите свою тему ВКР, прогресс, ближайшие дедлайны и просроченные этапы."},
            {"title": "Работа с этапами", "text": "Откройте тему ВКР и перейдите в этап. Вы можете указать прогресс, фактическую дату, добавить ссылку/файл и оставить комментарий."},
            {"title": "Уведомления", "text": "Проверяйте уведомления: система напоминает о приближающихся и просроченных сроках."},
        ],
        "supervisor": [
            {"title": "Ваш личный кабинет", "text": "На дашборде вы видите темы своих студентов, этапы на проверке и просрочки."},
            {"title": "Темы и этапы", "text": "В разделе «Темы ВКР» можно создать тему, назначить студента и открыть карточку темы. В карточке доступны этапы, статусы и сроки."},
            {"title": "Проверка работ", "text": "Открывайте этап, оставляйте замечания, меняйте статус (например, «На проверке»/«Выполнено») и прикрепляйте материалы."},
        ],
        "admin": [
            {"title": "Роль администратора", "text": "Администратор видит все темы и пользователей, может создавать темы ВКР и назначать руководителей."},
            {"title": "Администрирование", "text": "Через /admin доступны справочники (роли, группы, статусы, шаблоны этапов) и управление пользователями."},
            {"title": "Контроль процесса", "text": "Используйте дашборд и список тем для контроля прогресса и просрочек по всем ВКР."},
        ],
    }
    steps = steps_common + role_steps.get(role, role_steps["student"])
    return render(request, "core/onboarding.html", {"steps": steps, "role": role})


def _ensure_default_statuses():
    defaults = [
        (StageStatus.NOT_STARTED, "Не начат", "#6c757d"),
        (StageStatus.IN_PROGRESS, "В работе", "#f0ad4e"),
        (StageStatus.REVIEW, "На проверке", "#0d6efd"),
        (StageStatus.DONE, "Выполнено", "#198754"),
        (StageStatus.OVERDUE, "Просрочено", "#dc3545"),
    ]
    for code, name, color in defaults:
        StageStatus.objects.get_or_create(code=code, defaults={"name": name, "color": color})


def _ensure_default_stages():
    names = [
        "Согласование и утверждение темы",
        "Задание на выполнение ВКР",
        "Введение",
        "Раздел «Техническое задание»",
        "Проектирование (диаграммы, инфологическая модель данных)",
        "Разработка программного продукта",
        "Тестирование (функциональное/структурное)",
        "Руководство системного программиста",
        "Руководство оператора",
        "Охрана труда и БЖД",
        "Заключение",
        "Список использованных источников",
        "Приложения",
        "Оформление по методичке",
        "Нормоконтроль",
        "Отзыв руководителя / рецензия",
        "Допуск к защите",
    ]
    for i, name in enumerate(names, start=1):
        Stage.objects.get_or_create(order_num=i, defaults={"name": name, "default_days": i * 10})


def ensure_stage_plan(topic: Topic):
    """Автосоздание плана этапов для темы."""
    _ensure_default_statuses()
    _ensure_default_stages()
    not_started = StageStatus.objects.get(code=StageStatus.NOT_STARTED)
    stages = Stage.objects.all().order_by("order_num")
    start = topic.approved_date or timezone.localdate()
    for s in stages:
        plan_date = start + timedelta(days=(s.default_days or s.order_num * 10))
        WorkStage.objects.get_or_create(
            topic=topic,
            stage=s,
            defaults={"plan_date": plan_date, "status": not_started, "progress_percent": 0},
        )


def sync_stage_status(work_stage: WorkStage, save=True):
    """Обновляет статус/просрочку по факту и датам."""
    _ensure_default_statuses()
    code = work_stage.computed_status_code
    # если пользователь вручную поставил "На проверке" и срок не просрочен и не завершено — уважаем
    if work_stage.status and work_stage.status.code == StageStatus.REVIEW and code in (StageStatus.IN_PROGRESS, StageStatus.NOT_STARTED):
        pass
    else:
        work_stage.status = StageStatus.objects.get(code=code)
    if work_stage.fact_date and work_stage.progress_percent < 100:
        work_stage.progress_percent = 100
    if save:
        work_stage.save()


def log_action(user, action, entity, entity_id=None, details=""):
    if not user.is_authenticated:
        return
    ActivityLog.objects.create(user=user, action=action, entity=entity, entity_id=entity_id, details=details)


def build_notifications_for_user(user):
    """Простые уведомления о дедлайнах (создаются при открытии дашборда)."""
    today = timezone.localdate()
    soon = today + timedelta(days=3)
    qs = WorkStage.objects.select_related("topic", "stage", "topic__student", "topic__supervisor")
    if user.is_student():
        qs = qs.filter(topic__student=user)
    elif user.is_supervisor():
        qs = qs.filter(topic__supervisor=user)
    # просроченные
    for ws in qs.filter(fact_date__isnull=True, plan_date__lt=today)[:20]:
        text = f"Просрочен этап «{ws.stage.name}» по теме «{ws.topic.title}» (план: {ws.plan_date:%d.%m.%Y})."
        Notification.objects.get_or_create(user=user, text=text, link=reverse("topic_detail", args=[ws.topic_id]))
    # ближайшие
    for ws in qs.filter(fact_date__isnull=True, plan_date__gte=today, plan_date__lte=soon)[:20]:
        text = f"Скоро дедлайн: «{ws.stage.name}» по теме «{ws.topic.title}» (план: {ws.plan_date:%d.%m.%Y})."
        Notification.objects.get_or_create(user=user, text=text, link=reverse("topic_detail", args=[ws.topic_id]))


@login_required
def dashboard(request):
    user = request.user
    if not user.onboarding_completed:
        return redirect("onboarding")
    build_notifications_for_user(user)

    topics = Topic.objects.select_related("student", "supervisor", "student__group").prefetch_related("stages__status", "stages__stage")
    if user.is_student():
        topics = topics.filter(student=user)
    elif user.is_supervisor():
        topics = topics.filter(supervisor=user)

    topic_list = list(topics)
    all_stages = WorkStage.objects.filter(topic__in=topic_list).select_related("stage", "status", "topic")
    for ws in all_stages:
        # актуализируем статус "на лету" для отображения
        desired = ws.computed_status_code
        if ws.status.code != desired and not (ws.status.code == StageStatus.REVIEW and desired in (StageStatus.IN_PROGRESS, StageStatus.NOT_STARTED)):
            ws.status = StageStatus.objects.get(code=desired)
            ws.save(update_fields=["status", "progress_percent", "updated_at"])

    total_topics = len(topic_list)
    total_stages = all_stages.count()
    today = timezone.localdate()
    overdue = all_stages.filter(fact_date__isnull=True, plan_date__lt=today)
    soon = all_stages.filter(fact_date__isnull=True, plan_date__gte=today, plan_date__lte=today + timedelta(days=7))
    done = all_stages.filter(status__code=StageStatus.DONE).count()
    avg_progress = round(all_stages.aggregate(v=Avg("progress_percent"))["v"] or 0)

    notifications = request.user.notifications.filter(is_read=False)[:10]
    recent_logs = ActivityLog.objects.select_related("user")[:10] if (user.is_admin_role() or user.is_supervisor()) else []

    context = {
        "topics": topic_list,
        "total_topics": total_topics,
        "total_stages": total_stages,
        "done_stages": done,
        "overdue_stages": overdue.select_related("topic", "stage", "status")[:10],
        "overdue_count": overdue.count(),
        "soon_stages": soon.select_related("topic", "stage")[:10],
        "avg_progress": avg_progress,
        "notifications": notifications,
        "recent_logs": recent_logs,
    }
    return render(request, "core/dashboard.html", context)


class TopicListView(RoleRequiredMixin, ListView):
    model = Topic
    template_name = "core/topic_list.html"
    context_object_name = "topics"
    allowed_roles = (Role.SUPERVISOR, Role.ADMIN)

    def get_queryset(self):
        qs = Topic.objects.select_related("student", "supervisor", "student__group").order_by("-approved_date")
        user = self.request.user
        if user.is_supervisor() and not user.is_admin_role():
            qs = qs.filter(supervisor=user)
        q = self.request.GET.get("q", "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(student__full_name__icontains=q))
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        return ctx


class TopicCreateView(RoleRequiredMixin, CreateView):
    model = Topic
    form_class = TopicForm
    template_name = "core/topic_form.html"
    allowed_roles = (Role.SUPERVISOR, Role.ADMIN)

    def form_valid(self, form):
        response = super().form_valid(form)
        ensure_stage_plan(self.object)
        log_action(self.request.user, "create", "Topic", self.object.id, self.object.title)
        messages.success(self.request, "Тема ВКР создана. План этапов сформирован автоматически.")
        return response

    def get_success_url(self):
        return reverse("topic_detail", args=[self.object.pk])


class TopicUpdateView(RoleRequiredMixin, UpdateView):
    model = Topic
    form_class = TopicForm
    template_name = "core/topic_form.html"
    allowed_roles = (Role.SUPERVISOR, Role.ADMIN)

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.user.is_supervisor() and not self.request.user.is_admin_role():
            qs = qs.filter(supervisor=self.request.user)
        return qs

    def form_valid(self, form):
        response = super().form_valid(form)
        log_action(self.request.user, "update", "Topic", self.object.id, self.object.title)
        messages.success(self.request, "Тема ВКР обновлена.")
        return response

    def get_success_url(self):
        return reverse("topic_detail", args=[self.object.pk])


class TopicDetailView(LoginRequiredMixin, DetailView):
    model = Topic
    template_name = "core/topic_detail.html"
    context_object_name = "topic"

    def get_queryset(self):
        qs = Topic.objects.select_related("student", "supervisor", "student__group").prefetch_related(
            "stages__stage", "stages__status", "stages__comments__author", "stages__materials"
        )
        user = self.request.user
        if user.is_superuser or user.is_admin_role():
            return qs
        if user.is_supervisor():
            return qs.filter(supervisor=user)
        if user.is_student():
            return qs.filter(student=user)
        return qs.none()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        topic = self.object
        ensure_stage_plan(topic)
        stages = topic.stages.select_related("stage", "status").prefetch_related("comments__author", "materials")
        # sync statuses
        for ws in stages:
            desired = ws.computed_status_code
            if ws.status.code != desired and not (ws.status.code == StageStatus.REVIEW and desired in (StageStatus.IN_PROGRESS, StageStatus.NOT_STARTED)):
                ws.status = StageStatus.objects.get(code=desired)
                ws.save(update_fields=["status", "progress_percent", "updated_at"])
        ctx["stages"] = stages
        ctx["progress"] = topic.progress_percent
        ctx["overdue_count"] = topic.overdue_count()
        ctx["can_edit"] = self.request.user.is_admin_role() or (self.request.user.is_supervisor() and topic.supervisor_id == self.request.user.id)
        return ctx


@login_required
def work_stage_edit(request, pk):
    ws = get_object_or_404(WorkStage.objects.select_related("topic", "stage", "status"), pk=pk)
    topic = ws.topic
    user = request.user
    allowed = user.is_admin_role() or (user.is_supervisor() and topic.supervisor_id == user.id) or (user.is_student() and topic.student_id == user.id)
    if not allowed:
        messages.error(request, "Нет доступа к этому этапу.")
        return redirect("dashboard")

    if request.method == "POST":
        form = WorkStageForm(request.POST, instance=ws)
        comment_form = StageCommentForm(request.POST)
        material_form = MaterialForm(request.POST, request.FILES)
        if form.is_valid():
            ws = form.save(commit=False)
            # студенты не должны менять плановую дату
            if user.is_student() and not user.is_admin_role():
                ws.plan_date = WorkStage.objects.get(pk=pk).plan_date
            sync_stage_status(ws, save=False)
            ws.save()

            # опциональный комментарий
            c_text = comment_form.data.get("text", "").strip()
            if c_text:
                StageComment.objects.create(work_stage=ws, author=user, text=c_text)

            # опциональный материал
            title = material_form.data.get("title", "").strip()
            url = material_form.data.get("url", "").strip()
            file = request.FILES.get("file")
            if title or url or file:
                Material.objects.create(
                    work_stage=ws,
                    title=title or (file.name if file else "Материал"),
                    url=url,
                    file=file,
                    uploaded_by=user,
                )

            log_action(user, "update", "WorkStage", ws.id, f"{topic.title} / {ws.stage.name}")
            messages.success(request, "Этап обновлён.")
            return redirect("topic_detail", pk=topic.pk)
    else:
        form = WorkStageForm(instance=ws)
        comment_form = StageCommentForm()
        material_form = MaterialForm()

    # при просмотре страницы студент не редактирует плановую дату
    if user.is_student() and not user.is_admin_role():
        form.fields["plan_date"].disabled = True

    return render(request, "core/workstage_form.html", {
        "form": form,
        "comment_form": comment_form,
        "material_form": material_form,
        "ws": ws,
        "topic": topic,
    })


@login_required
def notifications_list(request):
    items = request.user.notifications.all()[:100]
    return render(request, "core/notifications.html", {"items": items})


@login_required
def notifications_mark_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    messages.success(request, "Уведомления отмечены как прочитанные.")
    return redirect("notifications")
