from datetime import time, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import (
    ActivityLog,
    Group,
    Material,
    Milestone,
    ReminderSetting,
    Role,
    Stage,
    StageComment,
    StageStatus,
    Topic,
    User,
    WorkStage,
)
from core.views import ensure_stage_plan


class Command(BaseCommand):
    help = "Создаёт роли, статусы, шаблон этапов, демо-данные и историю работы"

    def handle(self, *args, **options):
        roles = {}
        for code, title in [
            (Role.STUDENT, "Студент"),
            (Role.SUPERVISOR, "Руководитель"),
            (Role.ADMIN, "Администратор"),
            (Role.NORMOCONTROLLER, "Нормоконтролёр"),
        ]:
            roles[code], _ = Role.objects.get_or_create(name=code, defaults={"title": title})

        statuses = [
            (StageStatus.NOT_STARTED, "Не начат", "#6c757d"),
            (StageStatus.IN_PROGRESS, "В работе", "#f0ad4e"),
            (StageStatus.REVIEW, "На проверке", "#0d6efd"),
            (StageStatus.DONE, "Выполнено", "#198754"),
            (StageStatus.OVERDUE, "Просрочено", "#dc3545"),
        ]
        for code, name, color in statuses:
            StageStatus.objects.update_or_create(code=code, defaults={"name": name, "color": color})

        stage_names = [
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
        for i, name in enumerate(stage_names, start=1):
            Stage.objects.get_or_create(order_num=i, defaults={"name": name, "default_days": i * 10})

        today = timezone.localdate()
        group, _ = Group.objects.get_or_create(
            name="9/4-РПО-23/1",
            defaults={"specialty": "09.02.07 Информационные системы и программирование", "year": 2023},
        )
        group2, _ = Group.objects.get_or_create(
            name="9/4-РПО-23/2",
            defaults={"specialty": "09.02.07 Информационные системы и программирование", "year": 2023},
        )

        def get_user(username, full_name, role, **extra):
            password = extra.pop("password", "demo12345")
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"full_name": full_name, "role": role, "onboarding_completed": True, **extra},
            )
            if created:
                user.set_password(password)
                user.save()
            elif not user.onboarding_completed:
                user.onboarding_completed = True
                user.save(update_fields=["onboarding_completed"])
            return user

        admin_user = get_user("admin", "Администратор системы", roles[Role.ADMIN], is_staff=True, is_superuser=True, password="admin12345")
        if not admin_user.is_staff or not admin_user.is_superuser:
            admin_user.is_staff = True
            admin_user.is_superuser = True
            admin_user.save(update_fields=["is_staff", "is_superuser"])

        supervisor = get_user("supervisor", "Кириллов Денис Игоревич", roles[Role.SUPERVISOR], email="supervisor@example.com", password="supervisor12345")
        normocontroller = get_user("normocontrol", "Петрова Ольга Викторовна", roles[Role.NORMOCONTROLLER], email="normocontrol@example.com", password="normocontrol12345")
        student = get_user("student", "Сепетджян Артур Армемнович", roles[Role.STUDENT], group=group, email="student@example.com", password="student12345")
        student2 = get_user("student2", "Иванова Мария Сергеевна", roles[Role.STUDENT], group=group2, email="student2@example.com", password="student12345")

        topic, _ = Topic.objects.get_or_create(
            title="Разработка информационной системы сопровождения выполнения выпускных квалификационных работ с контролем этапов и сроков",
            defaults={
                "student": student,
                "supervisor": supervisor,
                "approved_date": today - timedelta(days=35),
                "status": Topic.TopicStatus.IN_PROGRESS,
                "description": "Учебный дипломный проект (MVP) с контролем этапов, сроков и уведомлениями.",
            },
        )
        topic2, _ = Topic.objects.get_or_create(
            title="Разработка сервиса учёта посещаемости и успеваемости студентов",
            defaults={
                "student": student2,
                "supervisor": supervisor,
                "approved_date": today - timedelta(days=20),
                "status": Topic.TopicStatus.IN_PROGRESS,
                "description": "Второй демо-проект для показа списков, фильтров и сводной аналитики.",
            },
        )
        for t in (topic, topic2):
            ensure_stage_plan(t)
        ReminderSetting.get_solo()

        # Разнообразные состояния этапов первой темы (выполнено / в работе / проверка / просрочено)
        first_stages = list(topic.stages.select_related("stage", "status").order_by("stage__order_num")[:6])
        status_map = {s.code: s for s in StageStatus.objects.all()}
        if len(first_stages) >= 6:
            for ws, done_days in zip(first_stages[:3], [30, 22, 12]):
                ws.status = status_map[StageStatus.DONE]
                ws.progress_percent = 100
                ws.fact_date = today - timedelta(days=done_days)
                ws.save()
            first_stages[3].status = status_map[StageStatus.IN_PROGRESS]
            first_stages[3].progress_percent = 55
            first_stages[3].plan_date = today + timedelta(days=4)
            first_stages[3].fact_date = None
            first_stages[3].save()
            first_stages[4].status = status_map[StageStatus.REVIEW]
            first_stages[4].progress_percent = 85
            first_stages[4].plan_date = today + timedelta(days=7)
            first_stages[4].fact_date = None
            first_stages[4].save()
            first_stages[5].status = status_map[StageStatus.OVERDUE]
            first_stages[5].progress_percent = 20
            first_stages[5].plan_date = today - timedelta(days=2)
            first_stages[5].fact_date = None
            first_stages[5].save()

        # Демо-комментарии и материалы
        if not StageComment.objects.exists() and first_stages:
            ws = first_stages[3]
            StageComment.objects.create(
                work_stage=ws, author=supervisor,
                text="Добавьте сравнение минимум 3 аналогов и таблицу критериев выбора стека.",
            )
            StageComment.objects.create(
                work_stage=ws, author=student,
                text="Принято, дополню обзор после тестирования прототипа.",
            )
            Material.objects.create(
                work_stage=ws, title="Черновик раздела с обзором аналогов",
                url="https://disk.example.com/vkr/draft-v1", uploaded_by=student, version=1,
            )
            Material.objects.create(
                work_stage=ws, title="Таблица критериев сравнения",
                url="https://disk.example.com/vkr/criteria", uploaded_by=student,
                review_status=Material.ReviewStatus.ACCEPTED, review_note="Принято без замечаний", version=2,
            )
            Material.objects.create(
                work_stage=first_stages[4], title="Проектирование: диаграммы",
                url="https://disk.example.com/vkr/diagrams", uploaded_by=student,
                review_status=Material.ReviewStatus.REWORK, review_note="Уточнить связи сущностей", version=1,
            )

        # Демо-записи журнала действий
        if not ActivityLog.objects.exists():
            for user, action, entity, details in [
                (supervisor, "create", "Topic", f"Утверждена тема: {topic.title}"),
                (supervisor, "create", "Topic", f"Утверждена тема: {topic2.title}"),
                (admin_user, "system", "User", "Созданы демо-пользователи и настройки напоминаний"),
                (student, "update", "WorkStage", "Обновлён прогресс этапа: Введение (100%)"),
                (supervisor, "review", "Material", "Таблица критериев сравнения: Принято"),
            ]:
                ActivityLog.objects.create(user=user, action=action, entity=entity, details=details, topic=topic)

        # Контрольные мероприятия
        for t, offset in [(topic, 0), (topic2, 10)]:
            if not t.milestones.exists():
                base = t.approved_date or today
                for kind, name, days in [
                    (Milestone.Kind.NORMOCONTROL, "Нормоконтроль", 50 + offset),
                    (Milestone.Kind.PREDEFENSE, "Предзащита", 65 + offset),
                    (Milestone.Kind.DEFENSE, "Защита ВКР", 80 + offset),
                ]:
                    Milestone.objects.get_or_create(
                        topic=t, kind=kind,
                        defaults={"name": name, "date": base + timedelta(days=days), "status": Milestone.Status.PLANNED},
                    )

        # Показываем разные состояния чек-листа допуска на двух демо-темах
        norm = topic.milestones.filter(kind=Milestone.Kind.NORMOCONTROL).first()
        if norm and norm.status != Milestone.Status.PASSED:
            norm.status = Milestone.Status.PASSED
            norm.result = "Допущено без замечаний"
            norm.save(update_fields=["status", "result"])
        pre = topic2.milestones.filter(kind=Milestone.Kind.PREDEFENSE).first()
        if pre and pre.status != Milestone.Status.PASSED:
            pre.status = Milestone.Status.PASSED
            pre.result = "Рекомендована к допуску"
            pre.save(update_fields=["status", "result"])
        defense_date = today + timedelta(days=14)
        if not topic2.admitted_to_defense:
            topic2.admitted_to_defense = True
            topic2.defense_grade = "отлично"
            topic2.defense_datetime = timezone.make_aware(timezone.datetime.combine(defense_date, time(10, 30)))
            topic2.defense_room = "Аудитория 204"
            topic2.defense_commission = "Председатель: Кириллов Д.И.; секретарь: Петрова О.В."
            topic2.save(update_fields=["admitted_to_defense", "defense_grade", "defense_datetime", "defense_room", "defense_commission"])
        def_m2 = topic2.milestones.filter(kind=Milestone.Kind.DEFENSE).first()
        if def_m2 and def_m2.date != defense_date:
            def_m2.date = defense_date
            def_m2.save(update_fields=["date"])

        self.stdout.write(self.style.SUCCESS("Демо-данные созданы."))
        self.stdout.write("Логины/пароли: admin/admin12345, supervisor/supervisor12345, student/student12345, student2/student12345, normocontrol/normocontrol12345")
