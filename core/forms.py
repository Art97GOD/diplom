from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import Material, StageComment, Topic, User, WorkStage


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
