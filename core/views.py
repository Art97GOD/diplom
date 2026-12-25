from datetime import timedelta
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.cache import cache
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .charts import donut_chart, horizontal_bars
from .forms import (
    BulkShiftForm,
    DefenseAdmissionForm,
    LoginForm,
    MaterialForm,
    MilestoneForm,
    PlanImportForm,
    RegisterForm,
    ReminderSettingForm,
    TopicProposalForm,
    TopicTransferForm,
    StageCommentForm,
    TopicForm,
    WorkStageForm,
)
from .models import (
    ActivityLog,
    Group,
    Material,
    Milestone,
    Notification,
    ReminderSetting,
    Role,
    Stage,
    StageChange,
    StageComment,
    StageStatus,
    Topic,
    User,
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


def _scope_topics(user):
    """Темы, доступные пользователю на чтение в аналитических разделах."""
    if user.is_reviewer():
        return Topic.objects.all()
    if user.is_supervisor():
        return Topic.objects.filter(supervisor=user)
    return Topic.objects.none()


def _client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (forwarded.split(",")[0].strip() if forwarded else "") or request.META.get("REMOTE_ADDR", "unknown")


class LoginView(auth_views.LoginView):
    template_name = "core/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        if not self.request.user.onboarding_completed:
            return reverse("onboarding")
        return super().get_success_url()

    def post(self, request, *args, **kwargs):
        username = (request.POST.get("username") or "").strip()
        ip = _client_ip(request)
        key = f"login_fail:{ip}:{username.lower()}"
        fails = cache.get(key, 0)
        limit = getattr(settings, "LOGIN_FAIL_LIMIT", 5)
        window = getattr(settings, "LOGIN_FAIL_WINDOW", 300)
        if fails >= limit:
            ActivityLog.objects.create(
                user=None, action="login_failed", entity="User",
                details=f"Вход заблокирован по лимиту попыток: {username} ({ip})",
            )
            form = self.get_form()
            form.add_error(None, "Слишком много неудачных попыток входа. Повторите через несколько минут.")
            return self.form_invalid(form)
        response = super().post(request, *args, **kwargs)
        if request.user.is_authenticated:
            cache.delete(key)
            ActivityLog.objects.create(
                user=request.user, action="login", entity="User", entity_id=request.user.id,
                details=f"Вход в систему ({ip})",
            )
        else:
            cache.set(key, fails + 1, window)
            ActivityLog.objects.create(
                user=None, action="login_failed", entity="User",
                details=f"Неудачная попытка входа: {username} ({ip})",
            )
        return response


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
        {"title": "Навигация", "text": "Используйте меню: «Дашборд» — главная страница, «Темы ВКР» — список тем, «Календарь» — дедлайны, «Контроль сроков» — проблемные этапы, «Отчёты» — экспорт."},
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
            {"title": "Контроль процесса", "text": "Используйте дашборд, календарь, контроль сроков и отчёты для мониторинга прогресса и просрочек по всем ВКР."},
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


def log_action(user, action, entity, entity_id=None, details="", topic=None):
    if not getattr(user, "is_authenticated", False):
        return
    ActivityLog.objects.create(user=user, action=action, entity=entity, entity_id=entity_id, details=details, topic=topic)


def notify_user(user, text, link="", category=Notification.Category.SYSTEM):
    # avoid duplicates for same user/text/link/day
    today = timezone.localdate()
    exists = Notification.objects.filter(user=user, text=text, link=link, created_at__date=today).exists()
    if not exists:
        Notification.objects.create(user=user, text=text, link=link, category=category)
        if getattr(settings, "EMAIL_NOTIFY_ENABLED", False) and getattr(user, "email", ""):
            send_mail(
                subject="ВКР Трекер: уведомление",
                message=text,
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", "vkr-tracker@example.com"),
                recipient_list=[user.email],
                fail_silently=True,
            )


def build_topic_timeline(topic, limit=40):
    """Единая хронология событий по теме: изменения этапов, комментарии, материалы, вехи, журнал."""
    events = []
    for c in StageChange.objects.filter(work_stage__topic=topic).select_related("user", "work_stage__stage")[:30]:
        events.append({
            "at": c.created_at,
            "kind": "Изменение этапа",
            "actor": c.user.full_name if c.user else "Система",
            "title": f"{c.work_stage.stage.name}: {c.field}",
            "detail": f"{c.old_value or '-'} -> {c.new_value or '-'}",
        })
    for c in StageComment.objects.filter(work_stage__topic=topic).select_related("author", "work_stage__stage")[:30]:
        events.append({
            "at": c.created_at,
            "kind": "Замечание",
            "actor": c.author.full_name if c.author else "Система",
            "title": c.work_stage.stage.name,
            "detail": c.text,
        })
    for m in Material.objects.filter(work_stage__topic=topic).select_related("uploaded_by", "work_stage__stage")[:30]:
        events.append({
            "at": m.created_at,
            "kind": "Материал",
            "actor": m.uploaded_by.full_name if m.uploaded_by else "Система",
            "title": f"{m.title} (v{m.version})",
            "detail": m.get_review_status_display(),
        })
    for m in Milestone.objects.filter(topic=topic)[:20]:
        if m.created_at:
            events.append({
                "at": m.created_at,
                "kind": "Мероприятие",
                "actor": "Система",
                "title": m.name,
                "detail": f"{m.get_status_display()} ({m.date:%d.%m.%Y})" if m.date else m.get_status_display(),
            })
    for l in topic.logs.select_related("user")[:40]:
        events.append({
            "at": l.created_at,
            "kind": "Действие",
            "actor": l.user.full_name if l.user else "Система",
            "title": l.action,
            "detail": l.details or l.entity,
        })
    events.sort(key=lambda e: e["at"], reverse=True)
    return events[:limit]


def build_notifications_for_user(user, force=False):
    """Уведомления о дедлайнах. force=True — сформировать даже если настройки выключены (ручной запуск)."""
    settings_obj = ReminderSetting.get_solo()
    if not settings_obj.enabled and not force:
        return 0
    today = timezone.localdate()
    soon = today + timedelta(days=settings_obj.days_before)
    qs = WorkStage.objects.select_related("topic", "stage", "topic__student", "topic__supervisor")
    if user.is_student():
        qs = qs.filter(topic__student=user)
    elif user.is_supervisor():
        qs = qs.filter(topic__supervisor=user)
    elif not (user.is_admin_role() or user.is_superuser):
        return 0
    created = 0
    if settings_obj.notify_overdue:
        for ws in qs.filter(fact_date__isnull=True, plan_date__lt=today)[:50]:
            text = f"Просрочен этап «{ws.stage.name}» по теме «{ws.topic.title}» (план: {ws.plan_date:%d.%m.%Y})."
            before = Notification.objects.filter(user=user, text=text, created_at__date=today).count()
            notify_user(user, text, reverse("topic_detail", args=[ws.topic_id]), Notification.Category.OVERDUE)
            after = Notification.objects.filter(user=user, text=text, created_at__date=today).count()
            created += max(0, after - before)
    if settings_obj.notify_deadline:
        for ws in qs.filter(fact_date__isnull=True, plan_date__gte=today, plan_date__lte=soon)[:50]:
            text = f"Скоро дедлайн: «{ws.stage.name}» по теме «{ws.topic.title}» (план: {ws.plan_date:%d.%m.%Y})."
            before = Notification.objects.filter(user=user, text=text, created_at__date=today).count()
            notify_user(user, text, reverse("topic_detail", args=[ws.topic_id]), Notification.Category.DEADLINE)
            after = Notification.objects.filter(user=user, text=text, created_at__date=today).count()
            created += max(0, after - before)
    return created


def build_notifications_for_all():
    total = 0
    for user in User.objects.filter(is_active=True).select_related("role"):
        if user.role_code in (Role.STUDENT, Role.SUPERVISOR, Role.ADMIN) or user.is_superuser:
            total += build_notifications_for_user(user, force=False)
    return total


@login_required
def dashboard(request):
    user = request.user
    if not user.onboarding_completed:
        return redirect("onboarding")
    build_notifications_for_user(user)

    topics = Topic.objects.select_related("student", "supervisor", "student__group").prefetch_related("stages__status", "stages__stage", "milestones")
    if user.is_student():
        topics = topics.filter(student=user)
    elif user.is_supervisor() and not user.is_reviewer():
        topics = topics.filter(supervisor=user)

    topic_list = list(topics)
    all_stages = WorkStage.objects.filter(topic__in=topic_list).select_related("stage", "status", "topic")
    for ws in all_stages:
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
    recent_logs = ActivityLog.objects.select_related("user").filter(topic__in=topic_list)[:10] if (user.is_reviewer() or user.is_supervisor()) else []
    upcoming_milestones = Milestone.objects.select_related("topic").filter(topic__in=topic_list, date__gte=today).order_by("date")[:8]

    status_counts = list(all_stages.values("status__name", "status__color").annotate(v=Count("id")))
    status_chart = donut_chart([
        {"label": row["status__name"] or "Без статуса", "value": row["v"], "color": row["status__color"] or "#6c757d"}
        for row in status_counts
    ])
    progress_chart = horizontal_bars([
        {"label": t.title[:45], "value": t.progress_percent,
         "color": "#dc3545" if t.overdue_count() else "#2d6cb5"}
        for t in topic_list[:10]
    ], label_width=280, empty_text="Тем для диаграммы пока нет.")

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
        "upcoming_milestones": upcoming_milestones,
        "status_chart": status_chart,
        "progress_chart": progress_chart,
        "today": today,
    }
    return render(request, "core/dashboard.html", context)


class TopicListView(RoleRequiredMixin, ListView):
    model = Topic
    template_name = "core/topic_list.html"
    context_object_name = "topics"
    allowed_roles = (Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)

    def get_queryset(self):
        qs = Topic.objects.select_related("student", "supervisor", "student__group").order_by("-approved_date")
        user = self.request.user
        if user.is_supervisor() and not user.is_reviewer():
            qs = qs.filter(supervisor=user)
        q = self.request.GET.get("q", "").strip()
        status = self.request.GET.get("status", "").strip()
        group = self.request.GET.get("group", "").strip()
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(student__full_name__icontains=q))
        if status:
            qs = qs.filter(status=status)
        if group:
            qs = qs.filter(student__group_id=group)
        return qs

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["q"] = self.request.GET.get("q", "").strip()
        ctx["status_filter"] = self.request.GET.get("status", "").strip()
        ctx["group_filter"] = self.request.GET.get("group", "").strip()
        ctx["statuses"] = Topic.TopicStatus.choices
        ctx["groups"] = Group.objects.order_by("name")
        return ctx


def ensure_default_milestones(topic: Topic):
    if topic.milestones.exists():
        return
    base = topic.approved_date or timezone.localdate()
    defaults = [
        (Milestone.Kind.NORMOCONTROL, "Нормоконтроль", base + timedelta(days=90)),
        (Milestone.Kind.PREDEFENSE, "Предзащита", base + timedelta(days=120)),
        (Milestone.Kind.DEFENSE, "Защита ВКР", base + timedelta(days=150)),
    ]
    for kind, name, date in defaults:
        Milestone.objects.create(topic=topic, kind=kind, name=name, date=date, status=Milestone.Status.PLANNED)

class TopicCreateView(RoleRequiredMixin, CreateView):
    model = Topic
    form_class = TopicForm
    template_name = "core/topic_form.html"
    allowed_roles = (Role.SUPERVISOR, Role.ADMIN)

    def form_valid(self, form):
        supervisor = form.cleaned_data.get("supervisor")
        limit = getattr(settings, "MAX_TOPICS_PER_SUPERVISOR", 10)
        if supervisor and not self.request.user.is_reviewer():
            if Topic.objects.filter(supervisor=supervisor).count() >= limit:
                messages.error(self.request, f"У руководителя {supervisor.full_name} достигнут лимит тем ({limit}).")
                return redirect("topic_list")
        response = super().form_valid(form)
        ensure_stage_plan(self.object)
        ensure_default_milestones(self.object)
        log_action(self.request.user, "create", "Topic", self.object.id, self.object.title, topic=self.object)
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
        log_action(self.request.user, "update", "Topic", self.object.id, self.object.title, topic=self.object)
        messages.success(self.request, "Тема ВКР обновлена.")
        return response

    def get_success_url(self):
        return reverse("topic_detail", args=[self.object.pk])


@role_required(Role.STUDENT)
def topic_propose(request):
    """Студент подаёт заявку на согласование темы ВКР."""
    if request.method == "POST":
        form = TopicProposalForm(request.POST)
        if form.is_valid():
            supervisor = form.cleaned_data.get("supervisor")
            limit = getattr(settings, "MAX_TOPICS_PER_SUPERVISOR", 10)
            if supervisor and Topic.objects.filter(supervisor=supervisor).count() >= limit:
                messages.error(request, f"У выбранного руководителя достигнут лимит тем ({limit}). Выберите другого руководителя.")
                return render(request, "core/topic_propose.html", {"form": form})
            topic = form.save(commit=False)
            topic.student = request.user
            topic.status = Topic.TopicStatus.PENDING
            topic.approval_note = ""
            topic.reviewed_at = None
            topic.save()
            log_action(request.user, "propose", "Topic", topic.id, f"Заявка на тему: {topic.title}", topic=topic)
            notify_user(topic.supervisor, f"Новая заявка на согласование темы: {topic.title}",
                        reverse("topic_review", args=[topic.pk]), Notification.Category.STATUS)
            messages.success(request, "Заявка отправлена руководителю на согласование.")
            return redirect("topic_detail", pk=topic.pk)
    else:
        form = TopicProposalForm(initial={"approved_date": timezone.localdate()})
    return render(request, "core/topic_propose.html", {"form": form})


@role_required(Role.SUPERVISOR, Role.ADMIN)
def topic_review(request, pk):
    """Руководитель утверждает или отклоняет заявку студента."""
    topic = get_object_or_404(Topic.objects.select_related("student", "supervisor"), pk=pk)
    if request.user.is_supervisor() and not request.user.is_admin_role() and topic.supervisor_id != request.user.id:
        messages.error(request, "Нет прав на согласование этой темы.")
        return redirect("dashboard")
    if request.method == "POST":
        decision = (request.POST.get("decision") or "").strip()
        note = (request.POST.get("approval_note") or "").strip()
        if decision in ("approve", "reject"):
            topic.status = Topic.TopicStatus.IN_PROGRESS if decision == "approve" else Topic.TopicStatus.REJECTED
            topic.approval_note = note
            topic.reviewed_at = timezone.now()
            if decision == "approve":
                topic.approved_date = timezone.localdate()
            topic.save()
            ensure_stage_plan(topic)
            ensure_default_milestones(topic)
            log_action(request.user, decision, "Topic", topic.id,
                       f"Тема {'утверждена' if decision == 'approve' else 'отклонена'}: {topic.title}. {note}", topic=topic)
            notify_user(topic.student,
                        f"Тема {'утверждена' if decision == 'approve' else 'отклонена'}: {topic.title}" + (f". {note}" if note else ""),
                        reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
            messages.success(request, "Решение по теме сохранено.")
            return redirect("topic_detail", pk=topic.pk)
        messages.error(request, "Выберите решение: утвердить или отклонить.")
    return render(request, "core/topic_review.html", {"topic": topic})


class TopicDetailView(LoginRequiredMixin, DetailView):
    model = Topic
    template_name = "core/topic_detail.html"
    context_object_name = "topic"

    def get_queryset(self):
        qs = Topic.objects.select_related("student", "supervisor", "student__group").prefetch_related(
            "stages__stage", "stages__status", "stages__comments__author", "stages__materials", "milestones", "logs__user"
        )
        user = self.request.user
        if user.is_reviewer():
            return qs
        if user.is_supervisor():
            return qs.filter(supervisor=user)
        if user.is_student():
            return qs.filter(student=user)
        return qs.none()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        topic = self.object
        if topic.status in (Topic.TopicStatus.IN_PROGRESS, Topic.TopicStatus.ON_REVIEW, Topic.TopicStatus.DONE):
            ensure_stage_plan(topic)
            ensure_default_milestones(topic)
        stages = topic.stages.select_related("stage", "status").prefetch_related("comments__author", "materials")
        for ws in stages:
            desired = ws.computed_status_code
            if ws.status.code != desired and not (ws.status.code == StageStatus.REVIEW and desired in (StageStatus.IN_PROGRESS, StageStatus.NOT_STARTED)):
                ws.status = StageStatus.objects.get(code=desired)
                ws.save(update_fields=["status", "progress_percent", "updated_at"])
        ctx["stages"] = stages
        ctx["progress"] = topic.progress_percent
        ctx["overdue_count"] = topic.overdue_count()
        user = self.request.user
        ctx["can_edit"] = user.is_admin_role() or (user.is_supervisor() and topic.supervisor_id == user.id)
        ctx["can_defense"] = ctx["can_edit"] or user.is_normocontroller()
        ctx["milestones"] = topic.milestones.all()
        ctx["milestone_form"] = MilestoneForm()
        ctx["bulk_shift_form"] = BulkShiftForm()
        ctx["logs"] = topic.logs.select_related("user")[:20]
        ctx["checklist"] = topic.defense_checklist()
        ctx["defense_form"] = DefenseAdmissionForm(instance=topic)
        ctx["transfer_form"] = TopicTransferForm()
        ctx["timeline"] = build_topic_timeline(topic)
        return ctx


@login_required
def work_stage_edit(request, pk):
    ws = get_object_or_404(WorkStage.objects.select_related("topic", "stage", "status", "topic__student", "topic__supervisor"), pk=pk)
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
            old = WorkStage.objects.get(pk=pk)
            old_status = old.status.code if old.status_id else ""
            old_plan = old.plan_date
            ws = form.save(commit=False)
            # студенты не должны менять плановую дату
            if user.is_student() and not user.is_admin_role():
                ws.plan_date = old.plan_date
            sync_stage_status(ws, save=False)
            ws.save()

            # уведомление о смене статуса
            settings_obj = ReminderSetting.get_solo()
            if settings_obj.notify_status_change and old_status and ws.status.code != old_status:
                text = f"Статус этапа «{ws.stage.name}» по теме «{topic.title}» изменён: {old.status.name} → {ws.status.name}."
                notify_user(topic.student, text, reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
                notify_user(topic.supervisor, text, reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)

            details = f"{topic.title} / {ws.stage.name}: статус {old_status} -> {ws.status.code}, прогресс {old.progress_percent}% -> {ws.progress_percent}%"
            if old_plan != ws.plan_date:
                details += f", план {old_plan} -> {ws.plan_date}"
            log_action(user, "update", "WorkStage", ws.id, details, topic=topic)

            # детальная история изменений этапа
            changes = [
                ("plan_date", old.plan_date, ws.plan_date),
                ("fact_date", old.fact_date, ws.fact_date),
                ("progress_percent", old.progress_percent, ws.progress_percent),
                ("status", old_status, ws.status.code),
            ]
            for field, before, after in changes:
                if before != after:
                    StageChange.objects.create(
                        work_stage=ws, user=user, field=field,
                        old_value="" if before is None else str(before),
                        new_value="" if after is None else str(after),
                    )

            # опциональный комментарий
            c_text = comment_form.data.get("text", "").strip()
            if c_text:
                StageComment.objects.create(work_stage=ws, author=user, text=c_text)
                log_action(user, "comment", "StageComment", ws.id, f"Комментарий к этапу: {ws.stage.name}", topic=topic)
                notify_user(topic.student if user != topic.student else topic.supervisor,
                            f"Новый комментарий по этапу «{ws.stage.name}» ({topic.title}).",
                            reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)

            # опциональный материал
            title = material_form.data.get("title", "").strip()
            url = material_form.data.get("url", "").strip()
            file = request.FILES.get("file")
            if title or url or file:
                if material_form.is_valid():
                    mat = material_form.save(commit=False)
                    mat.work_stage = ws
                    mat.uploaded_by = user
                    if not mat.title:
                        mat.title = file.name if file else "Материал"
                    mat.version = (ws.materials.count() or 0) + 1
                    mat.save()
                    log_action(user, "upload", "Material", mat.id, f"Материал: {mat.title} (v{mat.version})", topic=topic)
                    notify_user(topic.supervisor if user == topic.student else topic.student,
                                f"Новый материал по этапу «{ws.stage.name}» ({topic.title}).",
                                reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
                else:
                    messages.error(request, "Материал не загружен: проверьте файл.")
                    return render(request, "core/workstage_form.html", {
                        "form": form, "comment_form": comment_form, "material_form": material_form,
                        "ws": ws, "topic": topic, "changes": ws.changes.all()[:20],
                    })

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
        "changes": ws.changes.all()[:20],
    })


@login_required
def material_review(request, pk):
    material = get_object_or_404(Material.objects.select_related("work_stage__topic", "work_stage__topic__supervisor", "work_stage__topic__student"), pk=pk)
    topic = material.work_stage.topic
    user = request.user
    if not (user.is_admin_role() or (user.is_supervisor() and topic.supervisor_id == user.id)):
        messages.error(request, "Недостаточно прав для проверки материала.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        status = request.POST.get("review_status")
        note = (request.POST.get("review_note") or "").strip()
        valid = {c[0] for c in Material.ReviewStatus.choices}
        if status in valid:
            material.review_status = status
            material.review_note = note
            material.save(update_fields=["review_status", "review_note"])
            log_action(user, "review", "Material", material.id, f"{material.title}: {material.get_review_status_display()}", topic=topic)
            notify_user(topic.student, f"Материал «{material.title}» проверен: {material.get_review_status_display()}.",
                        reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
            messages.success(request, "Статус материала обновлён.")
    return redirect("topic_detail", pk=topic.pk)


@login_required
def notifications_list(request):
    items = request.user.notifications.all()[:100]
    return render(request, "core/notifications.html", {"items": items})


@login_required
def notifications_mark_read(request):
    request.user.notifications.filter(is_read=False).update(is_read=True)
    messages.success(request, "Уведомления отмечены как прочитанные.")
    return redirect("notifications")


@role_required(Role.SUPERVISOR, Role.ADMIN)
def notifications_generate(request):
    if request.method == "POST":
        if request.user.is_admin_role():
            count = build_notifications_for_all()
            messages.success(request, f"Сформировано уведомлений: {count}.")
        else:
            count = build_notifications_for_user(request.user, force=True)
            # also for supervised students
            for topic in Topic.objects.filter(supervisor=request.user).select_related("student"):
                count += build_notifications_for_user(topic.student, force=True)
            messages.success(request, f"Сформировано уведомлений: {count}.")
    return redirect("notifications")


def _calendar_base_month(request):
    today = timezone.localdate()
    month = request.GET.get("month")
    try:
        if month:
            year, mon = [int(x) for x in month.split("-")]
            return today.replace(year=year, month=mon, day=1)
    except Exception:
        pass
    return today.replace(day=1)


def _calendar_month_bounds(base):
    if base.month == 12:
        next_month = base.replace(year=base.year + 1, month=1, day=1)
    else:
        next_month = base.replace(month=base.month + 1, day=1)
    prev_month = (base - timedelta(days=1)).replace(day=1)
    return prev_month, next_month


def _calendar_filtered_topics(request):
    user = request.user
    topics = Topic.objects.select_related("student", "supervisor", "student__group")
    if user.is_supervisor() and not user.is_reviewer():
        topics = topics.filter(supervisor=user)
    group_id = request.GET.get("group") or ""
    student_id = request.GET.get("student") or ""
    if group_id.isdigit():
        topics = topics.filter(student__group_id=int(group_id))
    if student_id.isdigit():
        topics = topics.filter(student_id=int(student_id))
    return topics, group_id, student_id


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def calendar_view(request):
    user = request.user
    today = timezone.localdate()
    base = _calendar_base_month(request)
    prev_month, next_month = _calendar_month_bounds(base)

    topics, group_id, student_id = _calendar_filtered_topics(request)
    stages = WorkStage.objects.filter(topic__in=topics).select_related("topic", "stage", "status", "topic__student").order_by("plan_date")
    month_stages = stages.filter(plan_date__gte=base, plan_date__lt=next_month)
    milestones = Milestone.objects.filter(topic__in=topics, date__gte=base, date__lt=next_month).select_related("topic")

    # build calendar grid
    import calendar
    cal = calendar.Calendar(firstweekday=0)
    weeks = []
    for week in cal.monthdatescalendar(base.year, base.month):
        row = []
        for day in week:
            row.append({
                "date": day,
                "in_month": day.month == base.month,
                "is_today": day == today,
                "stages": [s for s in month_stages if s.plan_date == day],
                "milestones": [m for m in milestones if m.date == day],
            })
        weeks.append(row)

    upcoming = stages.filter(fact_date__isnull=True, plan_date__gte=today).order_by("plan_date")[:30]
    overdue = stages.filter(fact_date__isnull=True, plan_date__lt=today).order_by("plan_date")[:30]
    filter_query = ""
    if group_id:
        filter_query += f"&group={group_id}"
    if student_id:
        filter_query += f"&student={student_id}"
    context = {
        "base": base,
        "prev_month": prev_month,
        "next_month": next_month,
        "weeks": weeks,
        "upcoming": upcoming,
        "overdue": overdue,
        "month_stages": month_stages,
        "milestones": milestones,
        "groups": Group.objects.order_by("name"),
        "students": User.objects.filter(role__name=Role.STUDENT).order_by("full_name"),
        "selected_group": group_id,
        "selected_student": student_id,
        "filter_query": filter_query,
    }
    return render(request, "core/calendar.html", context)


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def export_calendar_ics(request):
    """Экспорт дедлайнов и контрольных мероприятий месяца в формате iCalendar (.ics)."""
    base = _calendar_base_month(request)
    _, next_month = _calendar_month_bounds(base)
    topics, _, _ = _calendar_filtered_topics(request)
    stages = WorkStage.objects.filter(topic__in=topics, plan_date__gte=base, plan_date__lt=next_month).select_related("topic", "stage")
    milestones = Milestone.objects.filter(topic__in=topics, date__gte=base, date__lt=next_month).select_related("topic")

    def esc(value):
        return str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//VKR Tracker//Calendar//RU",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
    ]
    for s in stages:
        lines += [
            "BEGIN:VEVENT",
            f"UID:stage-{s.pk}@vkr-tracker",
            f"DTSTART;VALUE=DATE:{s.plan_date:%Y%m%d}",
            f"DTEND;VALUE=DATE:{s.plan_date + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{esc('Этап: ' + s.stage.name + ' (' + s.topic.student.full_name + ')')}",
            f"DESCRIPTION:{esc(s.topic.title)}",
            "END:VEVENT",
        ]
    for m in milestones:
        if not m.date:
            continue
        lines += [
            "BEGIN:VEVENT",
            f"UID:milestone-{m.pk}@vkr-tracker",
            f"DTSTART;VALUE=DATE:{m.date:%Y%m%d}",
            f"DTEND;VALUE=DATE:{m.date + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{esc(m.name + ' (' + m.topic.student.full_name + ')')}",
            f"DESCRIPTION:{esc(m.topic.title)}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    resp = HttpResponse("\r\n".join(lines) + "\r\n", content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="vkr_calendar.ics"'
    return resp


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def control_center(request):
    user = request.user
    today = timezone.localdate()
    qs = WorkStage.objects.select_related("topic", "stage", "status", "topic__student", "topic__supervisor", "topic__student__group")
    if user.is_supervisor() and not user.is_reviewer():
        qs = qs.filter(topic__supervisor=user)

    f = (request.GET.get("filter") or "all").strip()
    q = (request.GET.get("q") or "").strip()
    group = (request.GET.get("group") or "").strip()
    if q:
        qs = qs.filter(Q(topic__title__icontains=q) | Q(topic__student__full_name__icontains=q) | Q(stage__name__icontains=q))
    if group:
        qs = qs.filter(topic__student__group_id=group)

    if f == "overdue":
        qs = qs.filter(fact_date__isnull=True, plan_date__lt=today)
    elif f == "soon":
        qs = qs.filter(fact_date__isnull=True, plan_date__gte=today, plan_date__lte=today + timedelta(days=7))
    elif f == "review":
        qs = qs.filter(status__code=StageStatus.REVIEW)
    elif f == "done":
        qs = qs.filter(status__code=StageStatus.DONE)
    elif f == "active":
        qs = qs.exclude(status__code=StageStatus.DONE)

    qs = qs.order_by("plan_date", "topic__title")

    counts = {
        "all": WorkStage.objects.filter(topic__supervisor=user).count() if (user.is_supervisor() and not user.is_admin_role()) else WorkStage.objects.count(),
        "overdue": (WorkStage.objects.filter(topic__supervisor=user) if (user.is_supervisor() and not user.is_admin_role()) else WorkStage.objects).filter(fact_date__isnull=True, plan_date__lt=today).count(),
        "soon": (WorkStage.objects.filter(topic__supervisor=user) if (user.is_supervisor() and not user.is_admin_role()) else WorkStage.objects).filter(fact_date__isnull=True, plan_date__gte=today, plan_date__lte=today + timedelta(days=7)).count(),
        "review": (WorkStage.objects.filter(topic__supervisor=user) if (user.is_supervisor() and not user.is_admin_role()) else WorkStage.objects).filter(status__code=StageStatus.REVIEW).count(),
    }

    # Сводная таблица "студент x этап"
    topics_qs = Topic.objects.select_related("student", "student__group", "supervisor").order_by("student__full_name")
    if user.is_supervisor() and not user.is_reviewer():
        topics_qs = topics_qs.filter(supervisor=user)
    matrix_stages = list(Stage.objects.order_by("order_num")[:10])
    matrix = []
    for t in topics_qs[:25]:
        by_stage = {ws.stage_id: ws for ws in t.stages.select_related("status")}
        cells = []
        for st in matrix_stages:
            ws = by_stage.get(st.pk)
            cells.append({
                "name": st.name,
                "code": ws.status.code if ws and ws.status else "",
                "color": ws.status.color if ws and ws.status else "#6c757d",
                "progress": ws.progress_percent if ws else 0,
            })
        matrix.append({"topic": t, "cells": cells})

    context = {
        "stages": qs[:300],
        "filter": f,
        "q": q,
        "group_filter": group,
        "groups": Group.objects.order_by("name"),
        "counts": counts,
        "today": today,
        "matrix_stages": matrix_stages,
        "matrix": matrix,
    }
    return render(request, "core/control_center.html", context)


@role_required(Role.SUPERVISOR, Role.ADMIN)
def control_bulk_action(request):
    """Массовые действия куратора по выбранным этапам (быстрая отметка)."""
    if request.method != "POST":
        return redirect("control_center")
    ids = [int(x) for x in request.POST.getlist("stage_ids") if str(x).isdigit()]
    action = (request.POST.get("action") or "").strip()
    qs = WorkStage.objects.filter(pk__in=ids).select_related("topic", "status")
    user = request.user
    if user.is_supervisor() and not user.is_reviewer():
        qs = qs.filter(topic__supervisor=user)
    today = timezone.localdate()
    count = 0
    done_status = StageStatus.objects.filter(code=StageStatus.DONE).first()
    for ws in qs:
        if action == "mark_done":
            ws.fact_date = today
            ws.progress_percent = 100
            if done_status:
                ws.status = done_status
            ws.save()
            log_action(user, "bulk_done", "WorkStage", ws.id, f"Этап отмечен выполненным: {ws.stage.name}", topic=ws.topic)
        elif action == "mark_overdue":
            ws.plan_date = today - timedelta(days=1)
            ws.fact_date = None
            sync_stage_status(ws, save=True)
            log_action(user, "bulk_overdue", "WorkStage", ws.id, f"Этап отмечен просроченным: {ws.stage.name}", topic=ws.topic)
        elif action == "shift_7":
            ws.plan_date = ws.plan_date + timedelta(days=7)
            sync_stage_status(ws, save=True)
            log_action(user, "bulk_shift", "WorkStage", ws.id, f"Срок сдвинут на 7 дней: {ws.stage.name}", topic=ws.topic)
        elif action == "remind":
            notify_user(
                ws.topic.student,
                f"Напоминание: этап «{ws.stage.name}» по теме «{ws.topic.title}» (план: {ws.plan_date:%d.%m.%Y}).",
                reverse("topic_detail", args=[ws.topic.pk]),
                Notification.Category.DEADLINE,
            )
            log_action(user, "bulk_remind", "WorkStage", ws.id, f"Напоминание по этапу: {ws.stage.name}", topic=ws.topic)
            count += 1
            continue
        else:
            messages.error(request, "Неизвестное действие.")
            return redirect("control_center")
        notify_user(ws.topic.student, f"По этапу «{ws.stage.name}» применено массовое действие куратора.",
                    reverse("topic_detail", args=[ws.topic.pk]), Notification.Category.STATUS)
        count += 1
    messages.success(request, f"Обработано этапов: {count}.")
    return redirect("control_center")


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def reports_view(request):
    user = request.user
    topics = Topic.objects.select_related("student", "supervisor", "student__group").prefetch_related("stages__status")
    if user.is_supervisor() and not user.is_reviewer():
        topics = topics.filter(supervisor=user)

    rows = []
    for t in topics:
        stages = list(t.stages.all())
        total = len(stages)
        done = sum(1 for s in stages if s.status.code == StageStatus.DONE)
        overdue = sum(1 for s in stages if s.fact_date is None and s.plan_date < timezone.localdate())
        rows.append({
            "topic": t,
            "total": total,
            "done": done,
            "overdue": overdue,
            "progress": t.progress_percent,
        })

    # group summary (в рамках видимых пользователю тем)
    group_summary = []
    for g in Group.objects.order_by("name"):
        g_topics = topics.filter(student__group=g)
        g_total = g_topics.count()
        if not g_total:
            continue
        g_stages = WorkStage.objects.filter(topic__in=g_topics)
        g_overdue = g_stages.filter(fact_date__isnull=True, plan_date__lt=timezone.localdate()).count()
        g_avg = round(g_stages.aggregate(v=Avg("progress_percent"))["v"] or 0)
        group_summary.append({"group": g, "topics": g_total, "overdue": g_overdue, "avg": g_avg})

    sup_summary = []
    if user.is_reviewer():
        for sup in User.objects.filter(role__name=Role.SUPERVISOR).order_by("full_name"):
            s_topics = Topic.objects.filter(supervisor=sup)
            s_stages = WorkStage.objects.filter(topic__in=s_topics)
            if s_topics.exists():
                sup_summary.append({
                    "supervisor": sup,
                    "topics": s_topics.count(),
                    "overdue": s_stages.filter(fact_date__isnull=True, plan_date__lt=timezone.localdate()).count(),
                    "avg": round(s_stages.aggregate(v=Avg("progress_percent"))["v"] or 0),
                })

    status_counts = list(
        WorkStage.objects.filter(topic__in=topics).values("status__name", "status__color").annotate(v=Count("id"))
    )
    status_chart = donut_chart([
        {"label": r["status__name"] or "Без статуса", "value": r["v"], "color": r["status__color"] or "#6c757d"}
        for r in status_counts
    ])
    group_chart = horizontal_bars([
        {"label": g["group"].name, "value": g["overdue"], "color": "#dc3545" if g["overdue"] else "#198754"}
        for g in group_summary
    ], label_width=190, empty_text="Нет данных по группам.")
    topic_chart = horizontal_bars([
        {"label": r["topic"].title[:45], "value": r["progress"],
         "color": "#dc3545" if r["overdue"] else "#2d6cb5"}
        for r in rows[:10]
    ], label_width=280, empty_text="Нет данных по темам.")

    context = {
        "rows": rows,
        "group_summary": group_summary,
        "sup_summary": sup_summary,
        "status_chart": status_chart,
        "group_chart": group_chart,
        "topic_chart": topic_chart,
    }
    return render(request, "core/reports.html", context)


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def export_topics_xlsx(request):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except Exception:
        messages.error(request, "Для экспорта нужен пакет openpyxl.")
        return redirect("reports")

    user = request.user
    topics = Topic.objects.select_related("student", "supervisor", "student__group").order_by("student__full_name")
    if user.is_supervisor() and not user.is_reviewer():
        topics = topics.filter(supervisor=user)

    wb = Workbook()
    ws = wb.active
    ws.title = "Темы ВКР"
    headers = ["№", "Тема ВКР", "Студент", "Группа", "Руководитель", "Статус темы", "Прогресс %", "Этапов", "Выполнено", "Просрочено"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")
        cell.alignment = Alignment(wrap_text=True)

    for i, t in enumerate(topics, start=1):
        stages = list(t.stages.select_related("status"))
        total = len(stages)
        done = sum(1 for s in stages if s.status.code == StageStatus.DONE)
        overdue = sum(1 for s in stages if s.fact_date is None and s.plan_date < timezone.localdate())
        ws.append([i, t.title, t.student.full_name, (t.student.group.name if t.student.group else ""), t.supervisor.full_name, t.get_status_display(), t.progress_percent, total, done, overdue])
        if overdue:
            for col in range(1, 11):
                ws.cell(row=ws.max_row, column=col).fill = PatternFill("solid", fgColor="FFE5E5")

    widths = [5, 55, 28, 16, 28, 16, 10, 10, 10, 12]
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + idx) if idx <= 26 else "A"].width = w
    # set widths properly
    from openpyxl.utils import get_column_letter
    for idx, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = w
    ws.freeze_panes = "A2"

    # sheet 2 - stages
    ws2 = wb.create_sheet("Этапы")
    headers2 = ["Тема ВКР", "Студент", "Этап", "Плановая дата", "Фактическая дата", "Прогресс %", "Статус"]
    ws2.append(headers2)
    for cell in ws2[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")

    stages_qs = WorkStage.objects.filter(topic__in=topics).select_related("topic", "topic__student", "stage", "status").order_by("topic__title", "stage__order_num")
    for s in stages_qs:
        ws2.append([s.topic.title, s.topic.student.full_name, s.stage.name, s.plan_date.strftime("%d.%m.%Y"), s.fact_date.strftime("%d.%m.%Y") if s.fact_date else "", s.progress_percent, s.status.name])
        if s.is_overdue:
            for col in range(1, 8):
                ws2.cell(row=ws2.max_row, column=col).fill = PatternFill("solid", fgColor="FFE5E5")
    for idx, w in enumerate([55, 28, 45, 14, 14, 10, 16], start=1):
        ws2.column_dimensions[get_column_letter(idx)].width = w
    ws2.freeze_panes = "A2"

    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="vkr_report.xlsx"'
    return resp


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def export_report_pdf(request):
    """Printable HTML report (user can save as PDF from browser) + also serves as report page."""
    user = request.user
    topics = Topic.objects.select_related("student", "supervisor", "student__group").prefetch_related("stages__status", "stages__stage")
    if user.is_supervisor() and not user.is_reviewer():
        topics = topics.filter(supervisor=user)
    rows = []
    for t in topics:
        stages = list(t.stages.select_related("status", "stage"))
        rows.append({
            "topic": t,
            "stages": stages,
            "progress": t.progress_percent,
            "overdue": sum(1 for s in stages if s.fact_date is None and s.plan_date < timezone.localdate()),
        })
    return render(request, "core/report_print.html", {"rows": rows, "today": timezone.localdate(), "generated_by": user})


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def export_report_pdf_file(request):
    """Генерация настоящего PDF-файла отчёта через WeasyPrint."""
    try:
        from weasyprint import HTML
    except Exception:
        messages.error(request, "Для PDF-экспорта установите пакет weasyprint.")
        return redirect("reports")
    user = request.user
    topics = Topic.objects.select_related("student", "supervisor", "student__group").prefetch_related("stages__status", "stages__stage")
    if user.is_supervisor() and not user.is_reviewer():
        topics = topics.filter(supervisor=user)
    rows = []
    for t in topics:
        stages = list(t.stages.select_related("status", "stage"))
        rows.append({
            "topic": t,
            "stages": stages,
            "progress": t.progress_percent,
            "overdue": sum(1 for s in stages if s.fact_date is None and s.plan_date < timezone.localdate()),
        })
    html = render(request, "core/report_print.html", {"rows": rows, "today": timezone.localdate(), "generated_by": user, "for_pdf": True})
    html_bytes = html.content.decode("utf-8")
    try:
        pdf_bytes = HTML(string=html_bytes, base_url=request.build_absolute_uri("/")).write_pdf()
    except Exception as exc:
        messages.error(request, f"Не удалось сформировать PDF: {exc}")
        return redirect("reports")
    resp = HttpResponse(pdf_bytes, content_type="application/pdf")
    resp["Content-Disposition"] = 'attachment; filename="vkr_report.pdf"'
    return resp


@role_required(Role.SUPERVISOR, Role.ADMIN)
def milestone_create(request, topic_pk):
    topic = get_object_or_404(Topic, pk=topic_pk)
    user = request.user
    if not (user.is_admin_role() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        form = MilestoneForm(request.POST)
        if form.is_valid():
            m = form.save(commit=False)
            m.topic = topic
            m.save()
            log_action(user, "create", "Milestone", m.id, f"{m.name} ({m.date})", topic=topic)
            messages.success(request, "Контрольное мероприятие добавлено.")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def milestone_update(request, pk):
    m = get_object_or_404(Milestone.objects.select_related("topic"), pk=pk)
    topic = m.topic
    user = request.user
    if not (user.is_admin_role() or user.is_normocontroller() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        form = MilestoneForm(request.POST, instance=m)
        if form.is_valid():
            form.save()
            log_action(user, "update", "Milestone", m.id, f"{m.name}: {m.get_status_display()}", topic=topic)
            messages.success(request, "Мероприятие обновлено.")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN)
def milestone_delete(request, pk):
    m = get_object_or_404(Milestone.objects.select_related("topic"), pk=pk)
    topic = m.topic
    user = request.user
    if not (user.is_admin_role() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        log_action(user, "delete", "Milestone", m.id, m.name, topic=topic)
        m.delete()
        messages.success(request, "Мероприятие удалено.")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN)
def bulk_shift_stages(request, topic_pk):
    topic = get_object_or_404(Topic, pk=topic_pk)
    user = request.user
    if not (user.is_admin_role() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        form = BulkShiftForm(request.POST)
        if form.is_valid():
            days = form.cleaned_data["shift_days"]
            only_future = form.cleaned_data["only_future"]
            qs = topic.stages.all()
            if only_future:
                qs = qs.filter(fact_date__isnull=True)
            count = 0
            for ws in qs:
                ws.plan_date = ws.plan_date + timedelta(days=days)
                sync_stage_status(ws, save=False)
                ws.save()
                count += 1
            log_action(user, "bulk_shift", "Topic", topic.id, f"Сдвиг этапов на {days} дн. ({count} шт.)", topic=topic)
            messages.success(request, f"Сдвинуты сроки этапов: {count} (на {days} дн.).")
        else:
            messages.error(request, "Проверьте значение сдвига.")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN)
def stage_add_to_topic(request, topic_pk):
    topic = get_object_or_404(Topic, pk=topic_pk)
    user = request.user
    if not (user.is_admin_role() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        plan_date = request.POST.get("plan_date")
        if name and plan_date:
            _ensure_default_statuses()
            max_order = Stage.objects.count() + 1
            st = Stage.objects.create(name=name, order_num=max_order, default_days=0)
            not_started = StageStatus.objects.get(code=StageStatus.NOT_STARTED)
            WorkStage.objects.create(topic=topic, stage=st, plan_date=plan_date, status=not_started, progress_percent=0)
            log_action(user, "create", "Stage", st.id, f"Добавлен этап: {name}", topic=topic)
            messages.success(request, "Этап добавлен в план.")
        else:
            messages.error(request, "Укажите название и плановую дату этапа.")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN)
def workstage_delete(request, pk):
    ws = get_object_or_404(WorkStage.objects.select_related("topic"), pk=pk)
    topic = ws.topic
    user = request.user
    if not (user.is_admin_role() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        name = ws.stage.name
        log_action(user, "delete", "WorkStage", ws.id, f"Удалён этап: {name}", topic=topic)
        ws.delete()
        messages.success(request, f"Этап «{name}» удалён из плана темы.")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def activity_log_view(request):
    user = request.user
    qs = ActivityLog.objects.select_related("user", "topic").order_by("-created_at")
    if user.is_supervisor() and not user.is_reviewer():
        qs = qs.filter(Q(topic__supervisor=user) | Q(user=user))
    action = (request.GET.get("action") or "").strip()
    entity = (request.GET.get("entity") or "").strip()
    q = (request.GET.get("q") or "").strip()
    if action:
        qs = qs.filter(action=action)
    if entity:
        qs = qs.filter(entity__icontains=entity)
    if q:
        qs = qs.filter(Q(details__icontains=q) | Q(topic__title__icontains=q) | Q(user__full_name__icontains=q))
    actions = ActivityLog.objects.values_list("action", flat=True).distinct().order_by("action")
    page = Paginator(qs, 30).get_page(request.GET.get("page"))
    query_params = request.GET.copy()
    query_params.pop("page", None)
    return render(request, "core/activity_log.html", {
        "logs": page, "page_obj": page, "query_string": query_params.urlencode(),
        "actions": actions, "action_filter": action, "entity_filter": entity, "q": q,
    })


@login_required
def profile_view(request):
    user = request.user
    pw_form = PasswordChangeForm(user=user)
    if request.method == "POST":
        if "change_password" in request.POST:
            pw_form = PasswordChangeForm(user=user, data=request.POST)
            if pw_form.is_valid():
                pw_form.save()
                update_session_auth_hash(request, pw_form.user)
                messages.success(request, "Пароль изменён.")
                return redirect("profile")
            messages.error(request, "Проверьте форму смены пароля.")
        else:
            full_name = (request.POST.get("full_name") or "").strip()
            email = (request.POST.get("email") or "").strip()
            if full_name:
                user.full_name = full_name
            user.email = email
            user.save(update_fields=["full_name", "email"])
            messages.success(request, "Профиль обновлён.")
            return redirect("profile")
    return render(request, "core/profile.html", {"pw_form": pw_form})


@role_required(Role.ADMIN, Role.SUPERVISOR)
def reminder_settings_view(request):
    settings_obj = ReminderSetting.get_solo()
    if request.method == "POST":
        if not request.user.is_admin_role():
            messages.error(request, "Только администратор может менять настройки напоминаний.")
            return redirect("reminder_settings")
        form = ReminderSettingForm(request.POST, instance=settings_obj)
        if form.is_valid():
            form.save()
            messages.success(request, "Настройки напоминаний сохранены.")
            return redirect("reminder_settings")
    else:
        form = ReminderSettingForm(instance=settings_obj)
    return render(request, "core/reminder_settings.html", {"form": form})


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def defense_admission(request, pk):
    """Оформление допуска к защите и параметров расписания защиты."""
    topic = get_object_or_404(Topic.objects.select_related("student", "supervisor"), pk=pk)
    user = request.user
    if not (user.is_reviewer() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав на оформление допуска по этой теме.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        form = DefenseAdmissionForm(request.POST, instance=topic)
        if form.is_valid():
            form.save()
            log_action(
                user, "admission", "Topic", topic.id,
                f"Допуск: {'да' if topic.admitted_to_defense else 'нет'}, оценка: {topic.defense_grade or '-'}, "
                f"защита: {topic.defense_datetime:%d.%m.%Y %H:%M}" if topic.defense_datetime else
                f"Допуск: {'да' if topic.admitted_to_defense else 'нет'}, оценка: {topic.defense_grade or '-'}",
                topic=topic,
            )
            notify_user(topic.student, f"Обновлены данные о допуске и защите по теме «{topic.title}».",
                        reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
            messages.success(request, "Данные о допуске и защите сохранены.")
        else:
            messages.error(request, "Проверьте форму допуска (дата и время защиты).")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN)
def topic_transfer(request, pk):
    """Передача темы другому руководителю с сохранением истории."""
    topic = get_object_or_404(Topic.objects.select_related("student", "supervisor"), pk=pk)
    user = request.user
    if not (user.is_admin_role() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав на передачу этой темы.")
        return redirect("topic_detail", pk=topic.pk)
    if request.method == "POST":
        form = TopicTransferForm(request.POST)
        if form.is_valid():
            old_supervisor = topic.supervisor
            new_supervisor = form.cleaned_data["new_supervisor"]
            reason = (form.cleaned_data.get("reason") or "").strip()
            topic.supervisor = new_supervisor
            topic.save(update_fields=["supervisor"])
            details = f"Руководитель изменён: {old_supervisor.full_name} -> {new_supervisor.full_name}"
            if reason:
                details += f". Причина: {reason}"
            log_action(user, "transfer", "Topic", topic.id, details, topic=topic)
            notify_user(new_supervisor, f"Вам передана тема ВКР: {topic.title}",
                        reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
            notify_user(old_supervisor, f"Тема ВКР передана другому руководителю: {topic.title}",
                        reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
            notify_user(topic.student, f"По вашей теме ВКР изменён руководитель: {new_supervisor.full_name}",
                        reverse("topic_detail", args=[topic.pk]), Notification.Category.STATUS)
            messages.success(request, "Тема передана новому руководителю.")
        else:
            messages.error(request, "Выберите корректного руководителя.")
    return redirect("topic_detail", pk=topic.pk)


@role_required(Role.SUPERVISOR, Role.ADMIN)
def plan_import(request, topic_pk):
    """Импорт плановых дат этапов из Excel (.xlsx) и скачивание шаблона."""
    topic = get_object_or_404(Topic.objects.select_related("supervisor"), pk=topic_pk)
    user = request.user
    if not (user.is_admin_role() or topic.supervisor_id == user.id):
        messages.error(request, "Нет прав на импорт плана этой темы.")
        return redirect("topic_detail", pk=topic.pk)

    if request.GET.get("template") == "1":
        try:
            from openpyxl import Workbook
            from openpyxl.styles import Font, PatternFill
            from openpyxl.utils import get_column_letter
        except Exception:
            messages.error(request, "Для работы с Excel нужен пакет openpyxl.")
            return redirect("topic_detail", pk=topic.pk)
        wb = Workbook()
        ws = wb.active
        ws.title = "План этапов"
        ws.append(["Номер этапа", "Название этапа", "Плановая дата (ГГГГ-ММ-ДД)"])
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E79")
        for ws_stage in topic.stages.select_related("stage").order_by("stage__order_num"):
            ws.append([ws_stage.stage.order_num, ws_stage.stage.name, ws_stage.plan_date.isoformat()])
        for idx, width in enumerate([14, 60, 28], start=1):
            ws.column_dimensions[get_column_letter(idx)].width = width
        buf = BytesIO()
        wb.save(buf)
        buf.seek(0)
        resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = 'attachment; filename="vkr_plan_template.xlsx"'
        return resp

    if request.method == "POST":
        form = PlanImportForm(request.POST, request.FILES)
        if form.is_valid():
            try:
                from openpyxl import load_workbook
            except Exception:
                messages.error(request, "Для импорта нужен пакет openpyxl.")
                return redirect("topic_detail", pk=topic.pk)
            uploaded = form.cleaned_data["file"]
            try:
                uploaded.seek(0)
                wb = load_workbook(uploaded, read_only=True, data_only=True)
                sheet = wb.active
                by_order = {ws.stage.order_num: ws for ws in topic.stages.select_related("stage")}
                by_name = {ws.stage.name.strip().lower(): ws for ws in by_order.values()}
                updated = 0
                for row in sheet.iter_rows(min_row=2, values_only=True):
                    if not row or len(row) < 3:
                        continue
                    order, name, raw_date = row[0], row[1], row[2]
                    if raw_date is None:
                        continue
                    target = None
                    if isinstance(order, (int, float)) and int(order) in by_order:
                        target = by_order[int(order)]
                    elif name:
                        target = by_name.get(str(name).strip().lower())
                    if target is None:
                        continue
                    if hasattr(raw_date, "date"):
                        new_date = raw_date.date()
                    elif hasattr(raw_date, "year") and hasattr(raw_date, "month") and hasattr(raw_date, "day"):
                        new_date = raw_date
                    else:
                        text = str(raw_date).strip().replace("/", "-").replace(".", "-")
                        try:
                            new_date = timezone.datetime.strptime(text[:10], "%Y-%m-%d").date()
                        except ValueError:
                            continue
                    target.plan_date = new_date
                    sync_stage_status(target, save=False)
                    target.save()
                    updated += 1
                wb.close()
            except Exception as exc:
                messages.error(request, f"Не удалось прочитать файл плана: {exc}")
                return redirect("topic_detail", pk=topic.pk)
            log_action(user, "import_plan", "Topic", topic.id, f"Импорт плана из Excel: обновлено этапов {updated}", topic=topic)
            if updated:
                messages.success(request, f"План обновлён из Excel: изменено этапов {updated}.")
            else:
                messages.warning(request, "Файл прочитан, но подходящих строк с датами не найдено.")
        else:
            messages.error(request, "Проверьте файл плана (нужен .xlsx до 5 МБ).")
    return redirect("topic_detail", pk=topic.pk)


def _schedule_entries(user, group_id="", supervisor_id=""):
    """Записи расписания защит с учётом прав доступа и фильтров."""
    topics = _scope_topics(user).select_related("student", "student__group", "supervisor").prefetch_related("milestones")
    if group_id.isdigit():
        topics = topics.filter(student__group_id=int(group_id))
    if supervisor_id.isdigit():
        topics = topics.filter(supervisor_id=int(supervisor_id))
    entries = []
    for topic in topics:
        defense = next((m for m in topic.milestones.all() if m.kind == Milestone.Kind.DEFENSE), None)
        date = topic.defense_datetime.date() if topic.defense_datetime else (defense.date if defense else None)
        if date is None and defense is None:
            continue
        entries.append({
            "topic": topic,
            "date": date,
            "time": topic.defense_datetime.time() if topic.defense_datetime else None,
            "room": topic.defense_room,
            "commission": topic.defense_commission,
            "admitted": topic.admitted_to_defense,
            "grade": topic.defense_grade,
            "status": defense.get_status_display() if defense else "Запланировано",
        })
    entries.sort(key=lambda e: (e["date"] or timezone.localdate().replace(year=2099), e["time"] or timezone.datetime.min.time()))
    return entries


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def schedule_view(request):
    group_id = (request.GET.get("group") or "").strip()
    supervisor_id = (request.GET.get("supervisor") or "").strip()
    entries = _schedule_entries(request.user, group_id, supervisor_id)
    return render(request, "core/schedule.html", {
        "entries": entries,
        "groups": Group.objects.order_by("name"),
        "supervisors": User.objects.filter(role__name=Role.SUPERVISOR).order_by("full_name"),
        "group_filter": group_id,
        "supervisor_filter": supervisor_id,
        "today": timezone.localdate(),
    })


def _ics_escape(value):
    return str(value).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def schedule_export_ics(request):
    """Экспорт расписания защит в iCalendar (.ics)."""
    entries = _schedule_entries(request.user, request.GET.get("group", ""), request.GET.get("supervisor", ""))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//VKR Tracker//Defense Schedule//RU", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for e in entries:
        if not e["date"]:
            continue
        dt_start = timezone.datetime.combine(e["date"], e["time"] or timezone.datetime.min.time())
        dt_end = dt_start + timedelta(hours=1)
        lines += [
            "BEGIN:VEVENT",
            f"UID:defense-{e['topic'].pk}@vkr-tracker",
            f"DTSTART:{dt_start:%Y%m%dT%H%M%S}",
            f"DTEND:{dt_end:%Y%m%dT%H%M%S}",
            f"SUMMARY:{_ics_escape('Защита ВКР: ' + e['topic'].student.full_name)}",
            f"DESCRIPTION:{_ics_escape(e['topic'].title + ' | Руководитель: ' + e['topic'].supervisor.full_name + ' | Аудитория: ' + (e['room'] or '-'))}",
            f"LOCATION:{_ics_escape(e['room'] or 'Не указана')}",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    resp = HttpResponse("\r\n".join(lines) + "\r\n", content_type="text/calendar; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="vkr_defenses.ics"'
    return resp


@role_required(Role.SUPERVISOR, Role.ADMIN, Role.NORMOCONTROLLER)
def schedule_export_xlsx(request):
    """Итоговая ведомость по защитам (с фильтром по группе)."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
    except Exception:
        messages.error(request, "Для экспорта ведомости нужен пакет openpyxl.")
        return redirect("schedule")
    entries = _schedule_entries(request.user, request.GET.get("group", ""), request.GET.get("supervisor", ""))
    wb = Workbook()
    ws = wb.active
    ws.title = "Ведомость защит"
    headers = ["N", "Группа", "Студент", "Тема ВКР", "Руководитель", "Допуск", "Оценка", "Дата защиты", "Время", "Аудитория", "Комиссия"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")
        cell.alignment = Alignment(wrap_text=True)
    for i, e in enumerate(entries, start=1):
        t = e["topic"]
        ws.append([
            i, t.student.group.name if t.student.group else "", t.student.full_name, t.title,
            t.supervisor.full_name, "Допущена" if t.admitted_to_defense else "Нет", t.defense_grade,
            e["date"].strftime("%d.%m.%Y") if e["date"] else "",
            e["time"].strftime("%H:%M") if e["time"] else "",
            e["room"], e["commission"],
        ])
    for idx, width in enumerate([5, 18, 28, 55, 28, 12, 12, 14, 8, 16, 40], start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width
    ws.freeze_panes = "A2"
    buf = BytesIO()
    wb.save(buf)
    buf.seek(0)
    resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = 'attachment; filename="vkr_defense_sheet.xlsx"'
    return resp
