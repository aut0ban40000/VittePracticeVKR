from django import forms

from admissions.models import Campaign, Direction, Tuition

class CatalogFilter(forms.Form):
    q = forms.CharField(label="Поиск по названию или коду", required=False, max_length=120,
                        widget=forms.SearchInput(attrs={"placeholder": "Например, 38.03.05"}))
    level = forms.ChoiceField(label="Уровень", required=False,
                              choices=[("", "Все уровни"), *Direction.Level.choices])

class TuitionFilter(forms.Form):
    direction = forms.ModelChoiceField(label="Направление", queryset=Direction.objects.none())
    campaign = forms.ModelChoiceField(label="Учебный год", queryset=Campaign.objects.none())
    form = forms.ChoiceField(label="Форма обучения", choices=[])

    def __init__(self, *args, direction=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["direction"].queryset = Direction.objects.filter(published=True)
        self.fields["campaign"].queryset = Campaign.objects.filter(
            tuition__source__official=True, tuition__source__confirmed=True,
        ).distinct()
        tariffs = Tuition.objects.filter(
            direction__published=True, source__confirmed=True, source__official=True,
        )
        if direction:
            tariffs = tariffs.filter(direction=direction)
        forms_found = tariffs.order_by("form").values_list("form", flat=True).distinct()
        self.fields["form"].choices = [("", "Выберите форму"), *[(value, value) for value in forms_found]]
        self.fields["direction"].empty_label = "Выберите направление"
        self.fields["campaign"].empty_label = "Выберите год"

class CalendarFilter(forms.Form):
    campaign = forms.ModelChoiceField(label="Кампания приема", queryset=Campaign.objects.none())

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["campaign"].queryset = Campaign.objects.filter(
            milestone__source__official=True, milestone__source__confirmed=True,
        ).distinct()
        self.fields["campaign"].empty_label = "Выберите кампанию"
