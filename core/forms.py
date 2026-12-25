import os
import zipfile

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import Group, Material, Milestone, ReminderSetting, Role, StageComment, Topic, User, WorkStage


class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Логин", widget=forms.TextInput(attrs={"class": "form-control"}))
    password = forms.CharField(label="Пароль", widget=forms.PasswordInput(attrs={"class": "form-control"}))


class TopicForm(forms.ModelForm):
    class Meta:
        model = Topic
        fields = ["title", "description", "student", "supervisor", "approved_date", "status"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "student": forms.Select(attrs={"class": "form-select"}),
            "supervisor": forms.Select(attrs={"class": "form-select"}),
            "approved_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["student"].queryset = User.objects.filter(role__name="student").order_by("full_name")
        self.fields["supervisor"].queryset = User.objects.filter(role__name="supervisor").order_by("full_name")


class WorkStageForm(forms.ModelForm):
    class Meta:
        model = WorkStage
        fields = ["plan_date", "fact_date", "progress_percent", "status", "comment", "material_url"]
        widgets = {
            "plan_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "fact_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "progress_percent": forms.NumberInput(attrs={"class": "form-control", "min": 0, "max": 100}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "comment": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
            "material_url": forms.URLInput(attrs={"class": "form-control", "placeholder": "https://..."}),
        }


class StageCommentForm(forms.ModelForm):
    class Meta:
        model = StageComment
        fields = ["text"]
        widgets = {"text": forms.Textarea(attrs={"class": "form-control", "rows": 3, "placeholder": "Замечание или комментарий..."})}
        labels = {"text": "Комментарий"}


class MaterialForm(forms.ModelForm):
    class Meta:
        model = Material
        fields = ["title", "url", "file"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Название материала"}),
            "url": forms.URLInput(attrs={"class": "form-control", "placeholder": "Ссылка (если без файла)"}),
            "file": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["title"].required = False

    def clean_file(self):
        return validate_uploaded_file(self.cleaned_data.get("file"))


def validate_uploaded_file(f):
    """Проверка имени, размера, MIME и сигнатуры загружаемого файла."""
    if not f:
        return f
    max_mb = 20
    if f.size > max_mb * 1024 * 1024:
        raise forms.ValidationError(f"Файл слишком большой (макс. {max_mb} МБ).")
    name = os.path.basename(f.name or "").lower()
    allowed = (".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".zip", ".txt")
    if not name.endswith(allowed):
        raise forms.ValidationError("Недопустимый тип файла. Разрешены: pdf, doc/docx, xls/xlsx, ppt/pptx, png/jpg, zip, txt.")
    ext = os.path.splitext(name)[1]
    declared = (getattr(f, "content_type", "") or "").lower()
    dangerous_types = ("application/x-msdownload", "application/x-sh", "application/x-executable", "text/html", "application/javascript")
    if any(t in declared for t in dangerous_types):
        raise forms.ValidationError("Загрузка исполняемых и HTML-файлов запрещена.")

    # Проверка магических байтов для форматов с однозначной сигнатурой
    signatures = {
        ".pdf": [b"%PDF-"],
        ".png": [b"\x89PNG\r\n\x1a\n"],
        ".jpg": [b"\xff\xd8\xff"],
        ".jpeg": [b"\xff\xd8\xff"],
        ".zip": [b"PK\x03\x04", b"PK\x05\x06"],
        ".docx": [b"PK\x03\x04"],
        ".xlsx": [b"PK\x03\x04"],
        ".pptx": [b"PK\x03\x04"],
    }
    if ext in signatures:
        try:
            f.seek(0)
            head = f.read(8)
            f.seek(0)
        except (AttributeError, OSError):
            return f
        if not any(head.startswith(sig) for sig in signatures[ext]):
            raise forms.ValidationError("Содержимое файла не соответствует расширению.")
        if ext in (".docx", ".xlsx", ".pptx"):
            prefix = {".docx": "word/", ".xlsx": "xl/", ".pptx": "ppt/"}[ext]
            try:
                with zipfile.ZipFile(f) as zf:
                    names = zf.namelist()
                f.seek(0)
            except (zipfile.BadZipFile, OSError):
                raise forms.ValidationError("Файл повреждён или не является архивом Office.")
            if not any(n.startswith(prefix) for n in names):
                raise forms.ValidationError("Архив не соответствует формату Office.")
    return f


class RegisterForm(UserCreationForm):
    full_name = forms.CharField(label="ФИО", max_length=150, widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Иванов Иван Иванович"}))
    email = forms.EmailField(label="Email", required=False, widget=forms.EmailInput(attrs={"class": "form-control", "placeholder": "you@example.com"}))
    role = forms.ModelChoiceField(label="Роль", queryset=Role.objects.none(), widget=forms.Select(attrs={"class": "form-select"}))
    group = forms.ModelChoiceField(label="Учебная группа (для студента)", queryset=Group.objects.none(), required=False, widget=forms.Select(attrs={"class": "form-select"}))

    class Meta:
        model = User
        fields = ("username", "full_name", "email", "role", "group", "password1", "password2")
        widgets = {
            "username": forms.TextInput(attrs={"class": "form-control", "placeholder": "Логин"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["role"].queryset = Role.objects.filter(name__in=[Role.STUDENT, Role.SUPERVISOR]).order_by("name")
        self.fields["group"].queryset = Group.objects.order_by("name")
        self.fields["password1"].widget.attrs.update({"class": "form-control"})
        self.fields["password2"].widget.attrs.update({"class": "form-control"})
        self.fields["password1"].help_text = "Минимум 8 символов, не только цифры."
        self.fields["password2"].help_text = "Повторите пароль."

    def clean(self):
        cleaned = super().clean()
        role = cleaned.get("role")
        group = cleaned.get("group")
        if role and role.name == Role.STUDENT and not group:
            self.add_error("group", "Студенту нужно выбрать учебную группу.")
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.full_name = self.cleaned_data["full_name"]
        user.email = self.cleaned_data.get("email", "")
        user.role = self.cleaned_data["role"]
        user.group = self.cleaned_data.get("group")
        user.onboarding_completed = False
        if commit:
            user.save()
        return user


class MilestoneForm(forms.ModelForm):
    class Meta:
        model = Milestone
        fields = ["kind", "name", "date", "status", "result", "comment"]
        widgets = {
            "kind": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "Например: Предзащита ВКР"}),
            "date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "result": forms.TextInput(attrs={"class": "form-control", "placeholder": "Оценка/результат (необязательно)"}),
            "comment": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }


class ReminderSettingForm(forms.ModelForm):
    class Meta:
        model = ReminderSetting
        fields = ["enabled", "days_before", "notify_overdue", "notify_deadline", "notify_status_change"]
        widgets = {
            "enabled": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "days_before": forms.NumberInput(attrs={"class": "form-control", "min": 1, "max": 30}),
            "notify_overdue": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "notify_deadline": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "notify_status_change": forms.CheckboxInput(attrs={"class": "form-check-input"}),
        }


class TopicProposalForm(forms.ModelForm):
    """Заявка студента на согласование темы ВКР с руководителем."""

    class Meta:
        model = Topic
        fields = ["title", "description", "supervisor", "approved_date"]
        widgets = {
            "title": forms.TextInput(attrs={"class": "form-control", "placeholder": "Название темы ВКР"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 4, "placeholder": "Цель, задачи, ожидаемый результат"}),
            "supervisor": forms.Select(attrs={"class": "form-select"}),
            "approved_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
        }
        labels = {"approved_date": "Планируемая дата начала"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["supervisor"].queryset = User.objects.filter(role__name=Role.SUPERVISOR).order_by("full_name")


class BulkShiftForm(forms.Form):
    shift_days = forms.IntegerField(label="Сдвиг (дней)", widget=forms.NumberInput(attrs={"class": "form-control", "placeholder": "например 7 или -3"}))
    only_future = forms.BooleanField(label="Только будущие/текущие этапы", required=False, initial=True, widget=forms.CheckboxInput(attrs={"class": "form-check-input"}))


class DefenseAdmissionForm(forms.ModelForm):
    """Допуск к защите и параметры расписания защиты."""

    class Meta:
        model = Topic
        fields = ["admitted_to_defense", "defense_grade", "defense_datetime", "defense_room", "defense_commission"]
        widgets = {
            "admitted_to_defense": forms.CheckboxInput(attrs={"class": "form-check-input"}),
            "defense_grade": forms.TextInput(attrs={"class": "form-control", "placeholder": "Например: отлично"}),
            "defense_datetime": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "defense_room": forms.TextInput(attrs={"class": "form-control", "placeholder": "Аудитория"}),
            "defense_commission": forms.TextInput(attrs={"class": "form-control", "placeholder": "Председатель и члены комиссии"}),
        }
        labels = {
            "admitted_to_defense": "Допущена к защите",
            "defense_grade": "Итоговая оценка",
            "defense_datetime": "Дата и время защиты",
            "defense_room": "Аудитория",
            "defense_commission": "Состав комиссии",
        }


class TopicTransferForm(forms.Form):
    """Передача темы другому руководителю."""

    new_supervisor = forms.ModelChoiceField(
        label="Новый руководитель",
        queryset=User.objects.none(),
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    reason = forms.CharField(
        label="Причина передачи",
        required=False,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 2}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_supervisor"].queryset = User.objects.filter(role__name=Role.SUPERVISOR).order_by("full_name")


class PlanImportForm(forms.Form):
    """Импорт плана этапов из Excel (.xlsx)."""

    file = forms.FileField(
        label="Файл плана (.xlsx)",
        widget=forms.ClearableFileInput(attrs={"class": "form-control"}),
    )

    def clean_file(self):
        f = self.cleaned_data.get("file")
        if f:
            if f.size > 5 * 1024 * 1024:
                raise forms.ValidationError("Файл плана не должен превышать 5 МБ.")
            if not (f.name or "").lower().endswith(".xlsx"):
                raise forms.ValidationError("Загрузите файл в формате .xlsx.")
            try:
                f.seek(0)
                head = f.read(4)
                f.seek(0)
            except (AttributeError, OSError):
                pass
            else:
                if not head.startswith(b"PK"):
                    raise forms.ValidationError("Файл не является архивом .xlsx.")
        return f
