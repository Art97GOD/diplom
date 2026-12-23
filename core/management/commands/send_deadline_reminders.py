from django.core.management.base import BaseCommand

from core.views import build_notifications_for_all


class Command(BaseCommand):
    help = "Формирует уведомления о дедлайнах и просрочках для всех пользователей"

    def handle(self, *args, **options):
        count = build_notifications_for_all()
        self.stdout.write(self.style.SUCCESS(f"Создано уведомлений: {count}"))
