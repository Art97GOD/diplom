from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Role(models.Model):
    STUDENT = "student"
    SUPERVISOR = "supervisor"
    ADMIN = "admin"
    NORMOCONTROLLER = "normocontroller"
    ROLE_CHOICES = [
        (STUDENT, "Студент"),
        (SUPERVISOR, "Руководитель"),
        (ADMIN, "Администратор"),
        (NORMOCONTROLLER, "Нормоконтролёр"),
    ]

    name = models.CharField("Код роли", max_length=32, choices=ROLE_CHOICES, unique=True)
    title = models.CharField("Название", max_length=100)

    class Meta:
        verbose_name = "Роль"
        verbose_name_plural = "Роли"

    def __str__(self):
        return self.title


class Group(models.Model):
    name = models.CharField("Название группы", max_length=50, unique=True)
    specialty = models.CharField("Специальность", max_length=200, blank=True)
    year = models.PositiveSmallIntegerField("Год набора", null=True, blank=True)

    class Meta:
        verbose_name = "Учебная группа"
        verbose_name_plural = "Учебные группы"
        ordering = ["name"]

    def __str__(self):
        return self.name


class User(AbstractUser):
    full_name = models.CharField("ФИО", max_length=150)
    role = models.ForeignKey(
        Role, on_delete=models.PROTECT, verbose_name="Роль", related_name="users", null=True, blank=True
    )
    group = models.ForeignKey(
        Group, on_delete=models.SET_NULL, verbose_name="Группа", related_name="students", null=True, blank=True
    )
    onboarding_completed = models.BooleanField("Обучение пройдено", default=False)

    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"
        ordering = ["full_name", "username"]

    def __str__(self):
        return self.full_name or self.username

    @property
    def role_code(self):
        return self.role.name if self.role else ""

    def is_student(self):
        return self.role_code == Role.STUDENT

    def is_supervisor(self):
        return self.role_code == Role.SUPERVISOR

    def is_admin_role(self):
        return self.role_code == Role.ADMIN or self.is_superuser

    def is_normocontroller(self):
        return self.role_code == Role.NORMOCONTROLLER

    def is_reviewer(self):
        """Право просматривать все темы и ставить допуск к защите."""
        return self.is_admin_role() or self.is_normocontroller()


class Topic(models.Model):
    class TopicStatus(models.TextChoices):
        DRAFT = "draft", "Черновик"
        PENDING = "pending", "На согласовании"
        REJECTED = "rejected", "Отклонена"
        IN_PROGRESS = "in_progress", "В работе"
        ON_REVIEW = "on_review", "На проверке"
        DONE = "done", "Завершена"

    title = models.CharField("Тема ВКР", max_length=500)
    description = models.TextField("Описание", blank=True)
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="Студент",
        related_name="student_topics",
    )
    supervisor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        verbose_name="Руководитель",
        related_name="supervised_topics",
    )
    approved_date = models.DateField("Дата утверждения", default=timezone.localdate)
    status = models.CharField("Статус темы", max_length=20, choices=TopicStatus.choices, default=TopicStatus.IN_PROGRESS)
    approval_note = models.TextField("Решение по согласованию", blank=True)
    reviewed_at = models.DateTimeField("Дата решения", null=True, blank=True)
    admitted_to_defense = models.BooleanField("Допущена к защите", default=False)
    defense_grade = models.CharField("Итоговая оценка", max_length=32, blank=True)
    defense_datetime = models.DateTimeField("Дата и время защиты", null=True, blank=True)
    defense_room = models.CharField("Аудитория", max_length=100, blank=True)
    defense_commission = models.CharField("Состав комиссии", max_length=255, blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Тема ВКР"
        verbose_name_plural = "Темы ВКР"
        ordering = ["-approved_date", "title"]

    def __str__(self):
        return self.title

    @property
    def progress_percent(self):
        stages = list(self.stages.all())
        if not stages:
            return 0
        return round(sum(s.progress_percent for s in stages) / len(stages))

    def overdue_count(self):
        today = timezone.localdate()
        return self.stages.filter(fact_date__isnull=True, plan_date__lt=today).count()

    def upcoming_count(self, days=7):
        today = timezone.localdate()
        return self.stages.filter(fact_date__isnull=True, plan_date__gte=today, plan_date__lte=today + timedelta(days=days)).count()

    def defense_checklist(self):
        """Контрольный чек-лист готовности темы к защите."""
        stages = list(self.stages.all())
        total = len(stages)
        done = sum(1 for s in stages if s.status_id and s.status.code == StageStatus.DONE)
        overdue = self.overdue_count()
        milestones = {m.kind: m for m in self.milestones.all()}
        normocontrol = milestones.get(Milestone.Kind.NORMOCONTROL)
        predefense = milestones.get(Milestone.Kind.PREDEFENSE)
        defense = milestones.get(Milestone.Kind.DEFENSE)
        materials_bad = Material.objects.filter(
            work_stage__topic=self, review_status=Material.ReviewStatus.REWORK
        ).count()
        items = [
            {
                "name": "Все этапы плана выполнены",
                "ok": total > 0 and done == total,
                "detail": f"Выполнено {done} из {total}",
            },
            {
                "name": "Нет просроченных этапов",
                "ok": overdue == 0,
                "detail": f"Просрочено: {overdue}",
            },
            {
                "name": "Нормоконтроль пройден",
                "ok": bool(normocontrol and normocontrol.status == Milestone.Status.PASSED),
                "detail": normocontrol.get_status_display() if normocontrol else "Не запланирован",
            },
            {
                "name": "Предзащита пройдена",
                "ok": bool(predefense and predefense.status == Milestone.Status.PASSED),
                "detail": predefense.get_status_display() if predefense else "Не запланирована",
            },
            {
                "name": "Материалы без замечаний на доработку",
                "ok": materials_bad == 0,
                "detail": f"На доработку: {materials_bad}",
            },
            {
                "name": "Допуск к защите оформлен",
                "ok": self.admitted_to_defense,
                "detail": "Допущена" if self.admitted_to_defense else "Ожидает допуска",
            },
        ]
        ready = sum(1 for item in items if item["ok"])
        return {"items": items, "ready": ready, "total": len(items), "all_ok": ready == len(items), "defense": defense}


class Stage(models.Model):
    """Шаблон этапа ВКР."""
    name = models.CharField("Название этапа", max_length=255)
    order_num = models.PositiveSmallIntegerField("Порядок", default=1)
    default_days = models.PositiveSmallIntegerField("Дней по умолчанию", null=True, blank=True)

    class Meta:
        verbose_name = "Этап (шаблон)"
        verbose_name_plural = "Этапы (шаблон)"
        ordering = ["order_num", "id"]

    def __str__(self):
        return f"{self.order_num}. {self.name}"


class StageStatus(models.Model):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    REVIEW = "review"
    DONE = "done"
    OVERDUE = "overdue"
    STATUS_CHOICES = [
        (NOT_STARTED, "Не начат"),
        (IN_PROGRESS, "В работе"),
        (REVIEW, "На проверке"),
        (DONE, "Выполнено"),
        (OVERDUE, "Просрочено"),
    ]

    code = models.CharField("Код", max_length=32, choices=STATUS_CHOICES, unique=True)
    name = models.CharField("Название", max_length=100)
    color = models.CharField("Цвет (hex)", max_length=20, default="#6c757d")

    class Meta:
        verbose_name = "Статус этапа"
        verbose_name_plural = "Статусы этапов"

    def __str__(self):
        return self.name


class WorkStage(models.Model):
    """Конкретный этап выполнения ВКР."""
    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, verbose_name="Тема ВКР", related_name="stages")
    stage = models.ForeignKey(Stage, on_delete=models.PROTECT, verbose_name="Этап")
    plan_date = models.DateField("Плановая дата")
    fact_date = models.DateField("Фактическая дата", null=True, blank=True)
    progress_percent = models.PositiveSmallIntegerField("Прогресс, %", default=0)
    status = models.ForeignKey(StageStatus, on_delete=models.PROTECT, verbose_name="Статус")
    comment = models.TextField("Комментарий/замечание", blank=True)
    material_url = models.URLField("Ссылка на материал", blank=True)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        verbose_name = "Этап выполнения"
        verbose_name_plural = "Этапы выполнения"
        ordering = ["stage__order_num", "id"]
        unique_together = ("topic", "stage")

    def __str__(self):
        return f"{self.topic} — {self.stage.name}"

    @property
    def is_overdue(self):
        return self.fact_date is None and self.plan_date < timezone.localdate()

    @property
    def days_left(self):
        return (self.plan_date - timezone.localdate()).days

    @property
    def computed_status_code(self):
        if self.fact_date or self.progress_percent >= 100:
            return StageStatus.DONE
        if self.is_overdue:
            return StageStatus.OVERDUE
        if self.progress_percent > 0:
            return StageStatus.IN_PROGRESS
        return StageStatus.NOT_STARTED


class StageChange(models.Model):
    """История изменений полей этапа выполнения ВКР."""
    work_stage = models.ForeignKey(WorkStage, on_delete=models.CASCADE, verbose_name="Этап", related_name="changes")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="Кто изменил")
    field = models.CharField("Поле", max_length=40)
    old_value = models.CharField("Было", max_length=120, blank=True)
    new_value = models.CharField("Стало", max_length=120, blank=True)
    created_at = models.DateTimeField("Время", auto_now_add=True)

    class Meta:
        verbose_name = "Изменение этапа"
        verbose_name_plural = "История изменений этапов"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.work_stage}: {self.field} ({self.old_value} -> {self.new_value})"


class StageComment(models.Model):
    work_stage = models.ForeignKey(WorkStage, on_delete=models.CASCADE, verbose_name="Этап", related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name="Автор")
    text = models.TextField("Текст замечания")
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Комментарий"
        verbose_name_plural = "Комментарии"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.author} — {self.created_at:%d.%m.%Y %H:%M}"


class Material(models.Model):
    class ReviewStatus(models.TextChoices):
        SUBMITTED = "submitted", "Отправлено"
        ACCEPTED = "accepted", "Принято"
        REWORK = "rework", "На доработку"

    work_stage = models.ForeignKey(WorkStage, on_delete=models.CASCADE, verbose_name="Этап", related_name="materials")
    title = models.CharField("Название", max_length=255)
    file = models.FileField("Файл", upload_to="materials/%Y/%m/", blank=True, null=True)
    url = models.URLField("Ссылка", blank=True)
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="Загрузил")
    review_status = models.CharField("Статус проверки", max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.SUBMITTED)
    review_note = models.TextField("Комментарий проверки", blank=True)
    version = models.PositiveSmallIntegerField("Версия", default=1)
    created_at = models.DateTimeField("Загружено", auto_now_add=True)

    class Meta:
        verbose_name = "Материал"
        verbose_name_plural = "Материалы"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} (v{self.version})"


class Notification(models.Model):
    class Category(models.TextChoices):
        DEADLINE = "deadline", "Дедлайн"
        OVERDUE = "overdue", "Просрочка"
        STATUS = "status", "Статус"
        SYSTEM = "system", "Система"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name="Пользователь", related_name="notifications")
    text = models.TextField("Текст")
    link = models.CharField("Ссылка", max_length=255, blank=True)
    category = models.CharField("Категория", max_length=20, choices=Category.choices, default=Category.SYSTEM)
    is_read = models.BooleanField("Прочитано", default=False)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Уведомление"
        verbose_name_plural = "Уведомления"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.text[:50]}"


class ActivityLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="Пользователь")
    action = models.CharField("Действие", max_length=100)
    entity = models.CharField("Сущность", max_length=100)
    entity_id = models.PositiveIntegerField("ID сущности", null=True, blank=True)
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Тема ВКР", related_name="logs")
    details = models.TextField("Детали", blank=True)
    created_at = models.DateTimeField("Время", auto_now_add=True)

    class Meta:
        verbose_name = "Журнал действий"
        verbose_name_plural = "Журнал действий"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%d.%m.%Y %H:%M} {self.action}"


class Milestone(models.Model):
    class Kind(models.TextChoices):
        PREDEFENSE = "predefense", "Предзащита"
        NORMOCONTROL = "normocontrol", "Нормоконтроль"
        DEFENSE = "defense", "Защита"
        OTHER = "other", "Другое"

    class Status(models.TextChoices):
        PLANNED = "planned", "Запланировано"
        PASSED = "passed", "Пройдено"
        FAILED = "failed", "Не пройдено"

    topic = models.ForeignKey(Topic, on_delete=models.CASCADE, verbose_name="Тема ВКР", related_name="milestones")
    kind = models.CharField("Тип", max_length=30, choices=Kind.choices, default=Kind.OTHER)
    name = models.CharField("Название", max_length=255)
    date = models.DateField("Дата", null=True, blank=True)
    status = models.CharField("Статус", max_length=20, choices=Status.choices, default=Status.PLANNED)
    result = models.CharField("Результат/оценка", max_length=255, blank=True)
    comment = models.TextField("Комментарий", blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)

    class Meta:
        verbose_name = "Контрольное мероприятие"
        verbose_name_plural = "Контрольные мероприятия"
        ordering = ["date", "id"]

    def __str__(self):
        return f"{self.topic}: {self.name}"


class ReminderSetting(models.Model):
    """Глобальные настройки напоминаний (одна запись)."""
    days_before = models.PositiveSmallIntegerField("Напоминать за N дней", default=3)
    notify_overdue = models.BooleanField("Уведомлять о просрочке", default=True)
    notify_deadline = models.BooleanField("Уведомлять о приближающемся дедлайне", default=True)
    notify_status_change = models.BooleanField("Уведомлять о смене статуса", default=True)
    enabled = models.BooleanField("Включено", default=True)

    class Meta:
        verbose_name = "Настройки напоминаний"
        verbose_name_plural = "Настройки напоминаний"

    def __str__(self):
        return f"Напоминания (за {self.days_before} дн.)"

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={"days_before": 3})
        return obj
