from datetime import timedelta

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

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

    def test_07_register_and_onboarding(self):
        """Тест 7: регистрация создаёт пользователя и направляет на онбординг."""
        response = self.client.post(
            reverse("register"),
            {
                "username": "new_student",
                "full_name": "Петров Пётр Петрович",
                "email": "petrov@example.com",
                "role": Role.objects.get(name=Role.STUDENT).pk,
                "group": Group.objects.first().pk,
                "password1": "StrongPass123!",
                "password2": "StrongPass123!",
            },
        )
        self.assertRedirects(response, reverse("onboarding"))
        user = User.objects.get(username="new_student")
        self.assertFalse(user.onboarding_completed)
        self.assertEqual(self.client.get(reverse("onboarding")).status_code, 200)
        self.client.post(reverse("onboarding"))
        user.refresh_from_db()
        self.assertTrue(user.onboarding_completed)

    def test_08_notifications_generate_and_read(self):
        """Тест 8: генерация уведомлений и отметка прочтения."""
        self.client.force_login(self.supervisor)
        response = self.client.post(reverse("notifications_generate"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Notification.objects.filter(user=self.supervisor).exists())
        self.client.post(reverse("notifications_read"))
        self.assertFalse(Notification.objects.filter(user=self.supervisor, is_read=False).exists())

    def test_09_bulk_shift_stages(self):
        """Тест 9: массовый сдвиг плановых дат этапов темы."""
        self.client.force_login(self.supervisor)
        ws = self.topic.stages.filter(fact_date__isnull=True).first()
        old_date = ws.plan_date
        response = self.client.post(
            reverse("bulk_shift_stages", args=[self.topic.pk]),
            {"shift_days": 5, "only_future": "on"},
        )
        self.assertEqual(response.status_code, 302)
        ws.refresh_from_db()
        self.assertEqual(ws.plan_date, old_date + timedelta(days=5))

    def test_10_add_and_delete_stage(self):
        """Тест 10: добавление и удаление дополнительного этапа темы."""
        self.client.force_login(self.supervisor)
        count_before = self.topic.stages.count()
        response = self.client.post(
            reverse("stage_add_to_topic", args=[self.topic.pk]),
            {"name": "Дополнительная проверка", "plan_date": timezone.localdate().isoformat()},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.topic.stages.count(), count_before + 1)
        ws = self.topic.stages.order_by("-pk").first()
        self.client.post(reverse("workstage_delete", args=[ws.pk]))
        self.assertEqual(self.topic.stages.count(), count_before)

    def test_11_material_review(self):
        """Тест 11: руководитель проверяет материал (принять / доработка)."""
        ws = self.topic.stages.first()
        material = Material.objects.create(
            work_stage=ws, title="Отчёт по главе", url="https://example.com/report",
            uploaded_by=self.student, version=2,
        )
        self.client.force_login(self.supervisor)
        response = self.client.post(
            reverse("material_review", args=[material.pk]),
            {"review_status": Material.ReviewStatus.ACCEPTED, "review_note": "Принято"},
        )
        self.assertEqual(response.status_code, 302)
        material.refresh_from_db()
        self.assertEqual(material.review_status, Material.ReviewStatus.ACCEPTED)
        self.assertEqual(material.review_note, "Принято")

    def test_12_exports_xlsx_pdf_ics(self):
        """Тест 12: экспорт Excel, PDF и календаря iCalendar."""
        self.client.force_login(self.supervisor)
        xlsx = self.client.get(reverse("export_xlsx"))
        self.assertEqual(xlsx.status_code, 200)
        self.assertTrue(xlsx["Content-Type"].startswith("application/"))
        self.assertTrue(xlsx.content[:2] == b"PK")

        pdf = self.client.get(reverse("export_pdf"))
        self.assertEqual(pdf.status_code, 200)
        self.assertEqual(pdf["Content-Type"], "application/pdf")
        self.assertTrue(pdf.content.startswith(b"%PDF"))

        ics = self.client.get(reverse("export_ics"))
        self.assertEqual(ics.status_code, 200)
        self.assertIn("BEGIN:VCALENDAR", ics.content.decode("utf-8"))

    def test_13_calendar_filters(self):
        """Тест 13: календарь фильтруется по группе и студенту."""
        self.client.force_login(self.supervisor)
        group_id = self.student.group_id
        response = self.client.get(reverse("calendar"), {"group": group_id})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(str(response.context["selected_group"]), str(group_id))
        self.assertTrue(Milestone.objects.exists())

    def test_14_admin_and_stage_change_history(self):
        """Тест 14: админ-панель доступна только суперпользователю, история изменений пишется."""
        self.client.force_login(self.student)
        self.assertEqual(self.client.get("/admin/").status_code, 302)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get("/admin/").status_code, 200)
        self.assertEqual(self.client.get("/admin/core/topic/").status_code, 200)
        self.assertEqual(self.client.get("/admin/core/stagechange/").status_code, 200)

        ws = self.topic.stages.first()
        self.client.force_login(self.supervisor)
        self.client.post(
            reverse("workstage_edit", args=[ws.pk]),
            {
                "plan_date": ws.plan_date.isoformat(), "fact_date": "",
                "progress_percent": "45", "status": ws.status_id,
            },
        )
        self.assertTrue(StageChange.objects.filter(work_stage=ws, field="progress_percent").exists())

    @override_settings(EMAIL_NOTIFY_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_15_email_notification(self):
        """Тест 15: при включённой почте уведомление отправляется на email пользователя."""
        mail.outbox = []
        self.student.email = "student@example.com"
        self.student.save(update_fields=["email"])
        ReminderSetting.get_solo()
        self.client.force_login(self.student)
        self.client.get(reverse("dashboard"))
        self.assertTrue(len(mail.outbox) >= 1)
        self.assertIn("student@example.com", mail.outbox[0].to)

    def test_16_topic_approval_workflow(self):
        """Тест 16: заявка студента утверждается руководителем, создаётся план этапов."""
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("topic_propose"),
            {
                "title": "Заявка на новую тему ВКР",
                "description": "Обоснование и цель работы",
                "supervisor": self.supervisor.pk,
                "approved_date": timezone.localdate().isoformat(),
            },
        )
        topic = Topic.objects.get(title="Заявка на новую тему ВКР")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(topic.status, Topic.TopicStatus.PENDING)
        self.assertEqual(topic.student, self.student)

        self.client.force_login(self.supervisor)
        self.assertEqual(self.client.get(reverse("topic_review", args=[topic.pk])).status_code, 200)
        response = self.client.post(
            reverse("topic_review", args=[topic.pk]),
            {"decision": "approve", "approval_note": "Тема актуальна"},
        )
        self.assertEqual(response.status_code, 302)
        topic.refresh_from_db()
        self.assertEqual(topic.status, Topic.TopicStatus.IN_PROGRESS)
        self.assertEqual(topic.approval_note, "Тема актуальна")
        self.assertEqual(topic.stages.count(), Stage.objects.count())
        self.assertTrue(self.student.notifications.filter(text__contains="утверждена").exists())

    def test_17_control_center_matrix_and_filters(self):
        """Тест 17: центр контроля показывает сводную таблицу и фильтры."""
        self.client.force_login(self.supervisor)
        response = self.client.get(reverse("control_center"), {"filter": "review"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["matrix"])
        self.assertTrue(response.context["matrix_stages"])
        self.assertIn("Сводная таблица", response.content.decode("utf-8"))

    def test_18_seed_demo_content_and_reminder_command(self):
        """Тест 18: демо-данные наполнены, команда напоминаний выполняется."""
        self.assertGreaterEqual(Topic.objects.count(), 2)
        self.assertGreaterEqual(StageComment.objects.count(), 2)
        self.assertGreaterEqual(Material.objects.count(), 3)
        self.assertGreaterEqual(ActivityLog.objects.count(), 5)
        self.assertGreaterEqual(Milestone.objects.count(), 6)
        statuses = set(ws.status.code for ws in WorkStage.objects.all())
        self.assertIn(StageStatus.DONE, statuses)
        self.assertIn(StageStatus.OVERDUE, statuses)
        call_command("send_deadline_reminders", verbosity=0)
        self.assertTrue(Notification.objects.exists())

    def test_19_curator_bulk_actions(self):
        """Тест 19: массовые действия куратора (выполнено / просрочено / сдвиг)."""
        self.client.force_login(self.supervisor)
        ws = self.topic.stages.filter(fact_date__isnull=True).first()
        self.assertIsNotNone(ws)
        response = self.client.post(
            reverse("control_bulk"), {"stage_ids": [ws.pk], "action": "mark_done"}
        )
        self.assertEqual(response.status_code, 302)
        ws.refresh_from_db()
        self.assertEqual(ws.progress_percent, 100)
        self.assertIsNotNone(ws.fact_date)

        ws2 = self.topic.stages.filter(fact_date__isnull=True).first()
        self.assertIsNotNone(ws2)
        self.client.post(reverse("control_bulk"), {"stage_ids": [ws2.pk], "action": "mark_overdue"})
        ws2.refresh_from_db()
        self.assertEqual(ws2.status.code, StageStatus.OVERDUE)

        old_plan = ws2.plan_date
        self.client.post(reverse("control_bulk"), {"stage_ids": [ws2.pk], "action": "shift_7"})
        ws2.refresh_from_db()
        self.assertEqual(ws2.plan_date, old_plan + timedelta(days=7))

        self.client.force_login(self.student)
        self.assertEqual(
            self.client.post(reverse("control_bulk"), {"stage_ids": [ws2.pk], "action": "mark_done"}).status_code,
            302,
        )
        ws2.refresh_from_db()
        self.assertNotEqual(ws2.progress_percent, 100)
