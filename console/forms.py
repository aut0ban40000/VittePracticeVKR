from django import forms

from admissions.models import Direction, GuideEntry, Source
from consultation.models import Membership

class UserEditForm(forms.Form):
    first_name = forms.CharField(label="Имя", max_length=120, required=False)
    role = forms.ChoiceField(label="Роль", choices=Membership.Role.choices)
    active = forms.BooleanField(label="Разрешить вход", required=False)

class SourceForm(forms.ModelForm):
    class Meta:
        model = Source
        fields = ["key", "title", "url", "checked_on", "status", "note", "official", "confirmed"]
        widgets = {
            "checked_on": forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
            "note": forms.Textarea(attrs={"rows": 3}),
        }
        help_texts = {
            "key": "Короткое уникальное обозначение латиницей.",
            "confirmed": "Отмечайте после сверки содержания с официальным документом.",
        }

class DirectionForm(forms.ModelForm):
    class Meta:
        model = Direction
        fields = ["code", "title", "level", "source", "published"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].queryset = Source.objects.filter(official=True)

    def clean_code(self):
        import re
        code = self.cleaned_data["code"].strip()
        if not re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{2}", code):
            raise forms.ValidationError("Введите код в формате 38.03.05.")
        return code

class GuideForm(forms.ModelForm):
    class Meta:
        model = GuideEntry
        fields = ["key", "kind", "title", "value", "note", "source", "position"]
        labels = {
            "key": "Обозначение", "kind": "Раздел", "title": "Заголовок", "value": "Текст",
            "note": "Примечание", "source": "Подтвержденный источник", "position": "Порядок",
        }
        widgets = {
            "value": forms.Textarea(attrs={"rows": 4}),
            "note": forms.Textarea(attrs={"rows": 3}),
        }
        help_texts = {"key": "Короткое обозначение латиницей. Должно быть уникальным в выбранном разделе."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].queryset = Source.objects.filter(official=True, confirmed=True)
