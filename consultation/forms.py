from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from admissions.models import Campaign, Direction, Source, Tuition
from consultation.models import Ticket, Topic

User = get_user_model()

class LoginForm(AuthenticationForm):
    username = forms.CharField(label="Имя для входа", max_length=150,
                               widget=forms.TextInput(attrs={"autocomplete": "username", "autofocus": True}))
    password = forms.CharField(label="Пароль", strip=False,
                               widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))
    error_messages = {
        "invalid_login": "Проверьте имя для входа и пароль.",
        "inactive": "Учетная запись отключена.",
    }

class RegisterForm(UserCreationForm):
    first_name = forms.CharField(label="Как к вам обращаться", max_length=120)
    username = forms.RegexField(
        label="Имя для входа", max_length=60, regex=r"^[a-zA-Z0-9._-]+$",
        help_text="Латинские буквы, цифры, точка, дефис или подчеркивание.",
        widget=forms.TextInput(attrs={"autocomplete": "username"}),
    )

    class Meta:
        model = User
        fields = ["first_name", "username"]

    def clean_username(self):
        name = self.cleaned_data["username"].lower()
        if User.objects.filter(username__iexact=name).exists():
            raise forms.ValidationError("Это имя уже занято. Выберите другое.")
        return name

class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name"]
        labels = {"first_name": "Как к вам обращаться"}

class TicketForm(forms.Form):
    direction = forms.ModelChoiceField(
        label="Программа", queryset=Direction.objects.none(), required=False,
        empty_label="Без привязки к программе",
    )
    topic = forms.ModelChoiceField(label="Тема", queryset=Topic.objects.none(), empty_label="Выберите тему")
    subject = forms.CharField(label="Заголовок", max_length=150,
                             widget=forms.TextInput(attrs={"placeholder": "Например, копия аттестата"}))
    body = forms.CharField(label="Ваш вопрос", max_length=2500,
                          help_text="Не указывайте паспортные данные и номера документов.",
                          widget=forms.Textarea(attrs={"rows": 5, "maxlength": 2500}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["direction"].queryset = Direction.objects.filter(published=True)
        self.fields["topic"].queryset = Topic.objects.filter(enabled=True)

class FollowUpForm(forms.Form):
    body = forms.CharField(label="Ваше сообщение", max_length=2500,
                          widget=forms.Textarea(attrs={"rows": 4, "maxlength": 2500}))

class ReplyForm(forms.Form):
    body = forms.CharField(label="Ответ абитуриенту", max_length=6000,
                          widget=forms.Textarea(attrs={"rows": 6, "maxlength": 6000}))
    source = forms.ModelChoiceField(
        label="Ссылка на источник", queryset=Source.objects.none(), required=False,
        empty_label="Выберите при необходимости",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].queryset = Source.objects.filter(official=True)

class StatusForm(forms.Form):
    status = forms.ChoiceField(label="Новый статус", choices=[])

    def __init__(self, *args, options=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["status"].choices = [(status.value, status.label) for status in options]

class TicketFilter(forms.Form):
    q = forms.CharField(label="Поиск по теме или номеру", max_length=150, required=False,
                        widget=forms.SearchInput())
    status = forms.ChoiceField(label="Статус", choices=[("", "Все статусы"), *Ticket.Status.choices],
                               required=False)

class FeedbackForm(forms.Form):
    text = forms.CharField(label="Что можно улучшить?", max_length=1800,
                           help_text="Для вопросов о поступлении используйте консультацию.",
                           widget=forms.Textarea(attrs={"rows": 5, "maxlength": 1800}))
    contact = forms.EmailField(label="Электронная почта для связи", required=False,
                               max_length=254, widget=forms.EmailInput(attrs={"autocomplete": "email"}))

class AssistantForm(forms.Form):
    direction = forms.ModelChoiceField(
        label="Программа", queryset=Direction.objects.none(), required=False,
        empty_label="Общий вопрос",
    )
    study_form = forms.ChoiceField(label="Форма обучения", required=False)
    campaign = forms.ModelChoiceField(label="Кампания приема", required=False,
                                      queryset=Campaign.objects.none(), empty_label="Не выбрана")
    body = forms.CharField(
        label="Вопрос помощнику", max_length=600,
        help_text="Напишите только вопрос о поступлении. Не вводите имя, контакты и номера документов.",
        widget=forms.Textarea(attrs={"rows": 4, "maxlength": 600,
                                     "placeholder": "Например, можно ли подать заявление через Госуслуги?"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["direction"].queryset = Direction.objects.filter(published=True)
        tariffs = Tuition.objects.filter(source__official=True, source__confirmed=True, direction__published=True)
        self.fields["study_form"].choices = [("", "Не выбрана"), *[
            (name, name) for name in tariffs.order_by("form").values_list("form", flat=True).distinct()
        ]]
        self.fields["campaign"].queryset = Campaign.objects.filter(
            tuition__in=tariffs,
        ).distinct()

    def clean(self):
        cleaned = super().clean()
        direction, study_form, campaign = (cleaned.get(name) for name in ("direction", "study_form", "campaign"))
        if study_form and direction:
            tariffs = Tuition.objects.filter(direction=direction, form=study_form,
                                              source__official=True, source__confirmed=True)
            if campaign:
                tariffs = tariffs.filter(campaign=campaign)
            if not tariffs.exists():
                self.add_error("study_form", "Для выбранной программы или года форма не подтверждена.")
        return cleaned
