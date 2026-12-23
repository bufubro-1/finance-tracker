"""Labeled inputs for synthetic single-unit openings, renames, archiving and first-run setup."""

from django import forms

from finance_tracker.finance_rules import parse_money_minor

from .account_rules import (
    ACCOUNT_UNITS, DEFAULT_REPORTING_CURRENCY, SUPPORTED_CURRENCIES, WEEKDAY_LABELS,
    clean_account_name, clean_flow_name, clean_goal_name, parse_opening_balance, parse_quantity,
)
from .financial_profile import INVALID_PROFILE_MESSAGE, parse_estimate
from .goals import ACCOUNT_NOT_FOUND_MESSAGE
from .models import ACCOUNT_KINDS
from .services import UpdateError

RECURRING_SCHEDULE_CHOICES = (
    (
        "Haftalık",
        tuple((f"w{day}", label) for day, label in WEEKDAY_LABELS.items()),
    ),
    (
        "Aylık",
        tuple((f"m{day}", f"Her ayın {day}. günü") for day in range(1, 29)),
    ),
)

REPORTING_CURRENCY_CHOICES = (
    ("TRY", "TL (TRY)"),
    ("USD", "USD"),
    ("EUR", "EUR"),
)


def _positive_money(value, currency):
    try:
        minor = parse_money_minor(value, currency)
    except ValueError:
        raise forms.ValidationError(
            "Sıfırdan büyük bir tutar girin; ondalık için nokta kullanın, en fazla 2 ondalık basamak."
        ) from None
    if minor <= 0:
        raise forms.ValidationError("Sıfırdan büyük bir tutar girin.")
    return value


class AccountCreationForm(forms.Form):
    name = forms.CharField(
        label="Hesap adı", max_length=100,
        help_text="Deneme hesabınız için benzersiz bir ad seçin (en fazla 100 karakter).",
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "off"}),
    )
    kind = forms.ChoiceField(
        label="Hesap türü", required=False, choices=list(ACCOUNT_KINDS.items()), initial="savings",
    )
    unit = forms.ChoiceField(
        label="Birim",
        choices=[("", "Birim seçin"), *ACCOUNT_UNITS.items()],
        help_text="Hesabın birimi oluşturulduktan sonra değiştirilemez.",
    )
    opening_balance = forms.CharField(
        label="Başlangıç tutarı", max_length=64,
        help_text="Seçilen birimdeki başlangıç tutarıdır (altın için gram). Yeni birikim sayılmaz. Ondalık ayırıcı olarak nokta kullanın; virgül kullanmayın.",
        widget=forms.TextInput(attrs={"inputmode": "decimal", "placeholder": "1000.00", "autocomplete": "off"}),
    )
    submission_key = forms.UUIDField(widget=forms.HiddenInput)

    def clean_name(self):
        try:
            return clean_account_name(self.cleaned_data["name"])
        except ValueError as error:
            raise forms.ValidationError(str(error)) from None

    def clean_kind(self):
        return self.cleaned_data["kind"] or "savings"

    def clean(self):
        data = super().clean()
        unit = data.get("unit")
        value = data.get("opening_balance")
        if not unit or not value:
            return data
        if unit == "gold":
            try:
                parse_quantity(value)
            except ValueError:
                self.add_error(
                    "opening_balance",
                    "Sıfır veya pozitif bir gram miktarı girin; ondalık için nokta kullanın, en fazla 8 ondalık basamak.",
                )
        elif unit in SUPPORTED_CURRENCIES:
            try:
                parse_opening_balance(value)
            except ValueError as error:
                self.add_error("opening_balance", str(error))
        return data


class OnboardingForm(forms.Form):
    reporting_currency = forms.ChoiceField(
        label="Raporlama para birimi",
        choices=REPORTING_CURRENCY_CHOICES,
        initial=DEFAULT_REPORTING_CURRENCY,
        help_text="Toplamlarınız bu para biriminde gösterilir. İlk hesabı oluşturduktan sonra değiştirilemez.",
    )
    amount_TRY = forms.CharField(
        label="TL başlangıç tutarı", required=False, max_length=64,
        help_text="İsteğe bağlı. En fazla 2 ondalık basamak, nokta kullanın (örnek: 1000.00).",
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    amount_USD = forms.CharField(
        label="USD başlangıç tutarı", required=False, max_length=64,
        help_text="İsteğe bağlı. En fazla 2 ondalık basamak, nokta kullanın (örnek: 500.00).",
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    amount_EUR = forms.CharField(
        label="EUR başlangıç tutarı", required=False, max_length=64,
        help_text="İsteğe bağlı. En fazla 2 ondalık basamak, nokta kullanın (örnek: 250.00).",
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    amount_gold = forms.CharField(
        label="Gram altın başlangıç tutarı", required=False, max_length=64,
        help_text="İsteğe bağlı. Gram cinsinden, en fazla 8 ondalık basamak, nokta kullanın (örnek: 2.5).",
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    submission_key = forms.UUIDField(widget=forms.HiddenInput)

    def clean(self):
        data = super().clean()
        for unit in ACCOUNT_UNITS:
            field_name = f"amount_{unit}"
            value = data.get(field_name, "")
            if not value or not value.strip():
                data[field_name] = ""
                continue
            if unit == "gold":
                try:
                    parse_quantity(value)
                except ValueError:
                    self.add_error(
                        field_name,
                        "Sıfır veya pozitif bir gram miktarı girin; ondalık için nokta kullanın, en fazla 8 ondalık basamak.",
                    )
            else:
                try:
                    parse_opening_balance(value)
                except ValueError as error:
                    self.add_error(field_name, str(error))
        return data


class AccountRenameForm(forms.Form):
    name = forms.CharField(
        label="Hesap adı", max_length=100,
        help_text="Hesabınız için benzersiz bir ad seçin (en fazla 100 karakter).",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    expected_version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)

    def clean_name(self):
        try:
            return clean_account_name(self.cleaned_data["name"])
        except ValueError as error:
            raise forms.ValidationError(str(error)) from None


class AccountArchiveForm(forms.Form):
    archived = forms.ChoiceField(choices=[("1", "1"), ("0", "0")], widget=forms.HiddenInput)
    expected_version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)

    def clean_archived(self):
        return self.cleaned_data["archived"] == "1"


class MoneyFlowForm(forms.Form):
    amount = forms.CharField(
        label="Tutar", max_length=64,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    direction = forms.ChoiceField(choices=[("add", "Para ekle"), ("withdraw", "Para çek")])
    expected_version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    submission_key = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, unit="USD", **kwargs):
        super().__init__(*args, **kwargs)
        self.unit = unit
        if unit == "gold":
            self.fields["amount"].help_text = (
                "Gram cinsinden tutar girin; ondalık için nokta kullanın (en fazla 8 ondalık basamak, örnek: 0.5)."
            )
            self.fields["amount"].widget.attrs["placeholder"] = "0.5"
        else:
            unit_name = ACCOUNT_UNITS.get(unit, unit)
            self.fields["amount"].help_text = (
                f"{unit_name} biriminde tutar girin; ondalık için nokta kullanın (en fazla 2 ondalık basamak, örnek: 100.00)."
            )
            self.fields["amount"].widget.attrs["placeholder"] = "100.00"

    def clean_amount(self):
        value = self.cleaned_data["amount"].strip()
        if self.unit == "gold":
            try:
                quantity = parse_quantity(value)
            except ValueError:
                raise forms.ValidationError(
                    "Sıfırdan büyük bir gram miktarı girin; ondalık için nokta kullanın, en fazla 8 ondalık basamak."
                ) from None
            if quantity <= 0:
                raise forms.ValidationError("Sıfırdan büyük bir gram miktarı girin.")
            return value
        return _positive_money(value, self.unit)


class MoneyFlowUndoForm(forms.Form):
    movement_id = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    expected_version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    submission_key = forms.UUIDField(widget=forms.HiddenInput)


class RecurringFlowForm(forms.Form):
    name = forms.CharField(
        label="Akış adı", max_length=100,
        help_text="En fazla 100 karakter (örnek: Maaş, Kira, Düzenli birikim).",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    direction = forms.ChoiceField(
        label="Yön",
        choices=[("add", "Para girişi"), ("withdraw", "Para çıkışı")],
    )
    amount = forms.CharField(
        label="Tutar", max_length=64,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    schedule = forms.ChoiceField(
        label="Sıklık",
        choices=RECURRING_SCHEDULE_CHOICES,
        help_text="İlk işlem bugünden sonraki ilk eşleşen günde, ayrıca onay sormadan otomatik olarak eklenir.",
    )
    start_date = forms.DateField(
        label="Başlangıç tarihi",
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="İlk işlem bu tarihten itibaren ve bugünden sonraki ilk eşleşen günde otomatik olarak kaydedilir.",
    )

    def __init__(self, *args, unit="USD", mode="create", **kwargs):
        super().__init__(*args, **kwargs)
        self.unit = unit
        self.mode = mode
        if unit == "gold":
            self.fields["amount"].help_text = (
                "Gram cinsinden tutar girin; ondalık için nokta kullanın (en fazla 8 ondalık basamak, örnek: 0.5)."
            )
            self.fields["amount"].widget.attrs["placeholder"] = "0.5"
        else:
            unit_name = ACCOUNT_UNITS.get(unit, unit)
            self.fields["amount"].help_text = (
                f"{unit_name} biriminde tutar girin; ondalık için nokta kullanın (en fazla 2 ondalık basamak, örnek: 100.00)."
            )
            self.fields["amount"].widget.attrs["placeholder"] = "100.00"
        if mode == "create":
            self.fields["submission_key"] = forms.UUIDField(widget=forms.HiddenInput)
        else:
            self.fields["expected_version"] = forms.IntegerField(min_value=1, widget=forms.HiddenInput)

    def clean_name(self):
        try:
            return clean_flow_name(self.cleaned_data["name"])
        except ValueError as error:
            raise forms.ValidationError(str(error)) from None

    def clean_amount(self):
        value = self.cleaned_data["amount"].strip()
        if self.unit == "gold":
            try:
                quantity = parse_quantity(value)
            except ValueError:
                raise forms.ValidationError(
                    "Sıfırdan büyük bir gram miktarı girin; ondalık için nokta kullanın, en fazla 8 ondalık basamak."
                ) from None
            if quantity <= 0:
                raise forms.ValidationError("Sıfırdan büyük bir gram miktarı girin.")
            return value
        return _positive_money(value, self.unit)

    def clean_schedule(self):
        value = self.cleaned_data["schedule"]
        if value.startswith("w") and value[1:].isdigit() and 1 <= int(value[1:]) <= 7:
            return ("weekday", int(value[1:]))
        if value.startswith("m") and value[1:].isdigit() and 1 <= int(value[1:]) <= 28:
            return ("month_day", int(value[1:]))
        raise forms.ValidationError("Geçerli bir sıklık seçin.")

    def parsed_schedule(self):
        kind, number = self.cleaned_data["schedule"]
        return (number, None) if kind == "weekday" else (None, number)


class RecurringFlowStopForm(forms.Form):
    expected_version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)


class GoalForm(forms.Form):
    name = forms.CharField(
        label="Hedef adı", max_length=100,
        help_text="En fazla 100 karakter (örnek: Tatil, Ev peşinatı).",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    target = forms.CharField(
        label="Hedef tutarı", max_length=64,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off", "placeholder": "10000.00"}),
    )
    target_date = forms.DateField(
        label="Son tarih",
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )

    def __init__(self, *args, currency, mode="create", **kwargs):
        super().__init__(*args, **kwargs)
        self.currency = currency
        self.fields["target"].help_text = (
            f"{ACCOUNT_UNITS.get(currency, currency)} biriminde tutar girin; ondalık için nokta kullanın "
            "(en fazla 2 ondalık basamak, örnek: 10000.00)."
        )
        if mode == "create":
            self.fields["submission_key"] = forms.UUIDField(widget=forms.HiddenInput)
        else:
            self.fields["expected_version"] = forms.IntegerField(min_value=1, widget=forms.HiddenInput)

    def clean_name(self):
        try:
            return clean_goal_name(self.cleaned_data["name"])
        except ValueError as error:
            raise forms.ValidationError(str(error)) from None

    def clean_target(self):
        return _positive_money(self.cleaned_data["target"].strip(), self.currency)


class GoalCloseForm(forms.Form):
    expected_version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)


class GoalAccountsForm(forms.Form):
    expected_version = forms.IntegerField(min_value=1)
    accounts = forms.TypedMultipleChoiceField(
        coerce=int, required=False, error_messages={"invalid_choice": ACCOUNT_NOT_FOUND_MESSAGE},
    )

    def __init__(self, *args, account_ids, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["accounts"].choices = [(pk, pk) for pk in account_ids]


class ProfileForm(forms.Form):
    income = forms.CharField(
        label="Aylık gelir tahmini", max_length=64, required=False,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    expenses = forms.CharField(
        label="Aylık gider tahmini", max_length=64, required=False,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    expected_version = forms.IntegerField(min_value=0, widget=forms.HiddenInput)

    def __init__(self, *args, currency, **kwargs):
        super().__init__(*args, **kwargs)
        self.currency = currency
        for name in ("income", "expenses"):
            self.fields[name].help_text = (
                f"{ACCOUNT_UNITS.get(currency, currency)} biriminde; ondalık için nokta kullanın (örnek: 1000.00). "
                "Bilmiyorsanız boş bırakın; 0 yazarsanız sıfır sayılır."
            )

    def _estimate(self, name):
        try:
            parse_estimate(self.cleaned_data[name], self.currency)
        except UpdateError as error:
            raise forms.ValidationError(str(error)) from None
        return self.cleaned_data[name]

    def clean_income(self):
        return self._estimate("income")

    def clean_expenses(self):
        return self._estimate("expenses")


class ReportScheduleForm(forms.Form):
    enabled = forms.BooleanField(label="Her ay otomatik rapor oluştur", required=False)
    month_day = forms.IntegerField(label="Ayın günü", min_value=1, max_value=28, help_text="1 ile 28 arasında bir gün.")
    at = forms.TimeField(
        label="Saat", input_formats=["%H:%M"], widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
    )
    expected_version = forms.IntegerField(min_value=0, widget=forms.HiddenInput)


class PriceForm(forms.Form):
    effective_date = forms.DateField(
        label="Fiyat tarihi",
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        help_text="Bugün veya daha önceki bir tarih seçin.",
    )
    unit_price = forms.CharField(
        label="Fiyat",
        max_length=64,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off", "placeholder": "34.50"}),
    )
    expected_latest_id = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    submission_key = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, currency=None, max_date=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.max_date = max_date
        if max_date is not None:
            self.fields["effective_date"].widget.attrs["max"] = max_date.isoformat()
        unit_hint = f"{currency} biriminde " if currency else ""
        self.fields["unit_price"].help_text = (
            f"{unit_hint}sıfırdan büyük fiyat girin; ondalık için nokta kullanın (en fazla 8 ondalık basamak)."
        )

    def clean_effective_date(self):
        value = self.cleaned_data["effective_date"]
        if self.max_date is not None and value > self.max_date:
            raise forms.ValidationError("Fiyat tarihi gelecekte olamaz.")
        return value

    def clean_unit_price(self):
        value = self.cleaned_data["unit_price"].strip()
        try:
            price = parse_quantity(value)
        except ValueError:
            raise forms.ValidationError(
                "Sıfırdan büyük geçerli bir fiyat girin; ondalık için nokta kullanın, en fazla 8 ondalık basamak."
            ) from None
        if price <= 0:
            raise forms.ValidationError("Fiyat sıfırdan büyük olmalıdır.")
        return value
