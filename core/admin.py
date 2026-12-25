from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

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


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("name", "title")


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "specialty", "year")
    search_fields = ("name",)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    fieldsets = DjangoUserAdmin.fieldsets + (
        ("Профиль", {"fields": ("full_name", "role", "group", "onboarding_completed")}),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ("Профиль", {"fields": ("full_name", "role", "group", "onboarding_completed")}),
    )
    list_display = ("username", "full_name", "role", "group", "is_staff", "is_active")
    list_filter = ("role", "group", "is_staff", "is_active")
    search_fields = ("username", "full_name", "email")


class WorkStageInline(admin.TabularInline):
    model = WorkStage
    extra = 0


class MilestoneInline(admin.TabularInline):
    model = Milestone
    extra = 0


@admin.register(Topic)
class TopicAdmin(admin.ModelAdmin):
    list_display = ("title", "student", "supervisor", "approved_date", "status", "admitted_to_defense", "defense_datetime")
    list_filter = ("status", "approved_date", "admitted_to_defense")
    search_fields = ("title", "student__full_name", "supervisor__full_name")
    inlines = [WorkStageInline, MilestoneInline]


@admin.register(Stage)
class StageAdmin(admin.ModelAdmin):
    list_display = ("order_num", "name", "default_days")
    ordering = ("order_num",)


@admin.register(StageStatus)
class StageStatusAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "color")


@admin.register(WorkStage)
class WorkStageAdmin(admin.ModelAdmin):
    list_display = ("topic", "stage", "plan_date", "fact_date", "progress_percent", "status")
    list_filter = ("status", "plan_date")
    search_fields = ("topic__title", "stage__name")


@admin.register(StageChange)
class StageChangeAdmin(admin.ModelAdmin):
    list_display = ("created_at", "work_stage", "user", "field", "old_value", "new_value")
    list_filter = ("field",)


@admin.register(StageComment)
class StageCommentAdmin(admin.ModelAdmin):
    list_display = ("work_stage", "author", "created_at")


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("title", "work_stage", "uploaded_by", "review_status", "version", "created_at")
    list_filter = ("review_status",)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("user", "text", "category", "is_read", "created_at")
    list_filter = ("is_read", "category")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "user", "action", "entity", "entity_id", "topic")
    list_filter = ("action", "entity")


@admin.register(Milestone)
class MilestoneAdmin(admin.ModelAdmin):
    list_display = ("topic", "kind", "name", "date", "status")
    list_filter = ("kind", "status")


@admin.register(ReminderSetting)
class ReminderSettingAdmin(admin.ModelAdmin):
    list_display = ("enabled", "days_before", "notify_overdue", "notify_deadline", "notify_status_change")
