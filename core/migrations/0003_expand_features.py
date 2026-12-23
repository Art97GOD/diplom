# Generated manually for feature expansion (A+B+C)

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0002_add_onboarding"),
    ]

    operations = [
        migrations.AddField(
            model_name="activitylog",
            name="topic",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="logs",
                to="core.topic",
                verbose_name="Тема ВКР",
            ),
        ),
        migrations.AddField(
            model_name="material",
            name="review_note",
            field=models.TextField(blank=True, verbose_name="Комментарий проверки"),
        ),
        migrations.AddField(
            model_name="material",
            name="review_status",
            field=models.CharField(
                choices=[("submitted", "Отправлено"), ("accepted", "Принято"), ("rework", "На доработку")],
                default="submitted",
                max_length=20,
                verbose_name="Статус проверки",
            ),
        ),
        migrations.AddField(
            model_name="material",
            name="version",
            field=models.PositiveSmallIntegerField(default=1, verbose_name="Версия"),
        ),
        migrations.AddField(
            model_name="notification",
            name="category",
            field=models.CharField(
                choices=[("deadline", "Дедлайн"), ("overdue", "Просрочка"), ("status", "Статус"), ("system", "Система")],
                default="system",
                max_length=20,
                verbose_name="Категория",
            ),
        ),
        migrations.CreateModel(
            name="Milestone",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("kind", models.CharField(choices=[("predefense", "Предзащита"), ("normocontrol", "Нормоконтроль"), ("defense", "Защита"), ("other", "Другое")], default="other", max_length=30, verbose_name="Тип")),
                ("name", models.CharField(max_length=255, verbose_name="Название")),
                ("date", models.DateField(blank=True, null=True, verbose_name="Дата")),
                ("status", models.CharField(choices=[("planned", "Запланировано"), ("passed", "Пройдено"), ("failed", "Не пройдено")], default="planned", max_length=20, verbose_name="Статус")),
                ("result", models.CharField(blank=True, max_length=255, verbose_name="Результат/оценка")),
                ("comment", models.TextField(blank=True, verbose_name="Комментарий")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Создано")),
                ("topic", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="milestones", to="core.topic", verbose_name="Тема ВКР")),
            ],
            options={
                "verbose_name": "Контрольное мероприятие",
                "verbose_name_plural": "Контрольные мероприятия",
                "ordering": ["date", "id"],
            },
        ),
        migrations.CreateModel(
            name="ReminderSetting",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("days_before", models.PositiveSmallIntegerField(default=3, verbose_name="Напоминать за N дней")),
                ("notify_overdue", models.BooleanField(default=True, verbose_name="Уведомлять о просрочке")),
                ("notify_deadline", models.BooleanField(default=True, verbose_name="Уведомлять о приближающемся дедлайне")),
                ("notify_status_change", models.BooleanField(default=True, verbose_name="Уведомлять о смене статуса")),
                ("enabled", models.BooleanField(default=True, verbose_name="Включено")),
            ],
            options={
                "verbose_name": "Настройки напоминаний",
                "verbose_name_plural": "Настройки напоминаний",
            },
        ),
    ]
