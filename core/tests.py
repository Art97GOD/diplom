from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    ActivityLog,
    Group,
    Material,
    Role,
    Stage,
    StageComment,
    StageStatus,
    Topic,
    User,
    WorkStage,
)


class VkrSystemTests(TestCase):
    """Функциональные тесты MVP: вход, роли, темы, этапы, сроки, материалы."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)
        cls.student = User.objects.get(username="student")
        cls.supervisor = User.objects.get(username="supervisor")
        cls.admin = User.objects.get(username="admin")
        cls.topic = Topic.objects.get(student=cls.student)

    def test_01_login_and_role_cabinet(self):
        """Тест 1: вход по логину/паролю и переход в личный кабинет."""
        response = self.client.post(
            reverse("login"),
            {"username": "student", "password": "student12345"},
        )
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self.assertEqual(self.student.role_code, Role.STUDENT)

    def test_02_student_sees_only_own_topic(self):
        """Тест 2: студент видит только свою тему ВКР."""
        other_group = Group.objects.create(name="Тестовая группа")
        other_student = User.objects.create_user(
            username="other_student", password="other12345",
            full_name="Другой Студент", role=Role.objects.get(name=Role.STUDENT),
            group=other_group,
        )
        other_topic = Topic.objects.create(
            title="Чужая тема", student=other_student, supervisor=self.supervisor,
            approved_date=timezone.localdate(),
        )
        self.client.force_login(self.student)
        self.assertEqual(
            self.client.get(reverse("topic_detail", args=[self.topic.pk])).status_code, 200
        )
        self.assertEqual(
            self.client.get(reverse("topic_detail", args=[other_topic.pk])).status_code, 404
        )

    def test_03_role_access_to_topic_creation(self):
        """Тест 3: создавать темы может только руководитель или администратор."""
        self.client.force_login(self.student)
        response = self.client.get(reverse("topic_create"))
        self.assertRedirects(response, reverse("dashboard"))

        self.client.force_login(self.supervisor)
        self.assertEqual(self.client.get(reverse("topic_create")).status_code, 200)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("topic_create")).status_code, 200)

    def test_04_stage_plan_created_with_topic(self):
        """Тест 4: при создании темы автоматически формируется план этапов."""
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("topic_create"),
            {
                "title": "Новая тема для теста",
                "description": "Проверка автосоздания этапов",
                "student": self.student.pk,
                "supervisor": self.supervisor.pk,
                "approved_date": timezone.localdate().isoformat(),
                "status": Topic.TopicStatus.IN_PROGRESS,
            },
        )
        self.assertEqual(response.status_code, 302)
        topic = Topic.objects.get(title="Новая тема для теста")
        self.assertEqual(topic.stages.count(), Stage.objects.count())
        self.assertTrue(
            ActivityLog.objects.filter(entity="Topic", entity_id=topic.pk).exists()
        )

    def test_05_overdue_stage_detected(self):
        """Тест 5: просроченный этап получает статус «Просрочено» и уведомление."""
        stage = self.topic.stages.first()
        stage.plan_date = timezone.localdate() - timedelta(days=1)
        stage.fact_date = None
        stage.progress_percent = 0
        stage.status = StageStatus.objects.get(code=StageStatus.NOT_STARTED)
        stage.save()

        self.assertEqual(stage.computed_status_code, StageStatus.OVERDUE)
        self.client.force_login(self.student)
        self.client.get(reverse("dashboard"))

        stage.refresh_from_db()
        self.assertEqual(stage.status.code, StageStatus.OVERDUE)
        self.assertTrue(
            self.student.notifications.filter(text__contains="Просрочен этап").exists()
        )

    def test_06_comment_and_material_saved(self):
        """Тест 6: замечание и ссылка на материал сохраняются по этапу."""
        stage = self.topic.stages.first()
        status = StageStatus.objects.get(code=StageStatus.IN_PROGRESS)
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("workstage_edit", args=[stage.pk]),
            {
                "plan_date": stage.plan_date.isoformat(),
                "fact_date": "",
                "progress_percent": "50",
                "status": status.pk,
                "comment": "Комментарий в карточке этапа",
                "material_url": "",
                "text": "Замечание руководителя",
                "title": "Черновик главы",
                "url": "https://example.com/draft",
            },
        )
        self.assertRedirects(response, reverse("topic_detail", args=[self.topic.pk]))
        self.assertTrue(
            StageComment.objects.filter(work_stage=stage, text="Замечание руководителя").exists()
        )
        self.assertTrue(
            Material.objects.filter(work_stage=stage, title="Черновик главы").exists()
        )
        stage.refresh_from_db()
        self.assertEqual(stage.progress_percent, 50)
