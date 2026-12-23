from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import Group, Milestone, ReminderSetting, Role, Stage, StageStatus, Topic, User
from core.views import ensure_stage_plan


class Command(BaseCommand):
    help = "Создаёт роли, статусы, шаблон этапов и демо-пользователей"

    def handle(self, *args, **options):
        roles = {}
        for code, title in [(Role.STUDENT, "Студент"), (Role.SUPERVISOR, "Руководитель"), (Role.ADMIN, "Администратор")]:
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

        group, _ = Group.objects.get_or_create(name="9/4-РПО-23/1", defaults={"specialty": "09.02.07 Информационные системы и программирование", "year": 2023})

        admin_user, created = User.objects.get_or_create(
            username="admin",
            defaults={"full_name": "Администратор системы", "role": roles[Role.ADMIN], "is_staff": True, "is_superuser": True, "onboarding_completed": True},
        )
        if created:
            admin_user.set_password("admin12345")
            admin_user.save()
        elif not admin_user.onboarding_completed:
            admin_user.onboarding_completed = True
            admin_user.save(update_fields=["onboarding_completed"])

        supervisor, created = User.objects.get_or_create(
            username="supervisor",
            defaults={"full_name": "Кириллов Денис Игоревич", "role": roles[Role.SUPERVISOR], "email": "supervisor@example.com", "onboarding_completed": True},
        )
        if created:
            supervisor.set_password("supervisor12345")
            supervisor.save()
        elif not supervisor.onboarding_completed:
            supervisor.onboarding_completed = True
            supervisor.save(update_fields=["onboarding_completed"])

        student, created = User.objects.get_or_create(
            username="student",
            defaults={"full_name": "Сепетджян Артур Армемнович", "role": roles[Role.STUDENT], "group": group, "email": "student@example.com", "onboarding_completed": True},
        )
        if created:
            student.set_password("student12345")
            student.save()
        elif not student.onboarding_completed:
            student.onboarding_completed = True
            student.save(update_fields=["onboarding_completed"])

        topic, t_created = Topic.objects.get_or_create(
            title="Разработка информационной системы сопровождения выполнения выпускных квалификационных работ с контролем этапов и сроков",
            defaults={
                "student": student,
                "supervisor": supervisor,
                "approved_date": timezone.localdate() - timedelta(days=10),
                "status": Topic.TopicStatus.IN_PROGRESS,
                "description": "Учебный дипломный проект (MVP).",
            },
        )
        ensure_stage_plan(topic)
        ReminderSetting.get_solo()

        # demo milestones
        if not topic.milestones.exists():
            base = topic.approved_date or timezone.localdate()
            for kind,name,days in [(Milestone.Kind.NORMOCONTROL,"Нормоконтроль",40),(Milestone.Kind.PREDEFENSE,"Предзащита",55),(Milestone.Kind.DEFENSE,"Защита ВКР",70)]:
                Milestone.objects.get_or_create(topic=topic, kind=kind, defaults={"name":name, "date": base+timedelta(days=days), "status": Milestone.Status.PLANNED})

        self.stdout.write(self.style.SUCCESS("Демо-данные созданы."))
        self.stdout.write("Логины/пароли: admin/admin12345, supervisor/supervisor12345, student/student12345")
