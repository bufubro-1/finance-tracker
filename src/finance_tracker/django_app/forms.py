"""Labeled inputs for synthetic USD openings and account updates."""

from django import forms

from finance_tracker.finance_rules import currency_scale, parse_money_minor

from .account_rules import clean_account_name, parse_opening_balance, parse_quantity
from .models import ACCOUNT_KINDS, ASSET_CURRENCIES, COIN_KARATS


class AccountCreationForm(forms.Form):
    name = forms.CharField(
        label="Hesap adı", max_length=100,
        help_text="Deneme hesabınız için benzersiz bir ad seçin (en fazla 100 karakter).",
        widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "off"}),
    )
    kind = forms.ChoiceField(
        label="Hesap türü", required=False, choices=list(ACCOUNT_KINDS.items()), initial="savings",
    )
    currency = forms.ChoiceField(
        label="Para birimi", choices=[("", "Para birimi seçin"), ("USD", "USD — ABD doları (2 ondalık basamak)")],
        help_text="Bu prototip için USD seçin. İlk finansal kayıttan sonra para birimi değiştirilemez.",
    )
    opening_balance = forms.CharField(
        label="Açılış bakiyesi (USD)", max_length=64,
        help_text="Deneme amaçlı başlangıç tutarıdır; yeni birikim sayılmaz. Ondalık ayırıcı olarak nokta kullanın (örnek: 1000.00). Sıfır veya pozitif tutar, en fazla 2 ondalık basamak; virgül kullanmayın.",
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

    def clean_opening_balance(self):
        value = self.cleaned_data["opening_balance"]
        try:
            parse_opening_balance(value)
        except ValueError as error:
            raise forms.ValidationError(str(error)) from None
        return value


HOLDING_ROWS = 5  # shortcut: fixed rows, five assets per submission; add a formset when that is too few


class AccountUpdateForm(forms.Form):
    effective_date = forms.DateField(
        label="Geçerlilik tarihi", help_text="Gelecek bir tarih girilemez (UTC).",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    cash = forms.CharField(
        required=False, max_length=64,
        widget=forms.TextInput(attrs={"inputmode": "decimal", "autocomplete": "off"}),
    )
    reason = forms.CharField(
        label="Neden", required=False, max_length=200,
        help_text="Aynı tarihte nakit veya 'Yeni toplam' kaydı varsa zorunludur; 'Üstüne ekle' için isteğe bağlıdır.",
        widget=forms.TextInput(attrs={"autocomplete": "off"}),
    )
    expected_version = forms.IntegerField(min_value=1, widget=forms.HiddenInput)
    submission_key = forms.UUIDField(widget=forms.HiddenInput)

    def __init__(self, *args, currency, today, **kwargs):
        super().__init__(*args, **kwargs)
        self.currency = currency
        self.fields["effective_date"].widget.attrs["max"] = today.isoformat()
        self.fields["cash"].label = f"Nakit bakiyesi ({currency})"
        self.fields["cash"].help_text = (
            f"Boş bırakılırsa nakit değişmez. Ondalık için nokta, en fazla {currency_scale(currency)} basamak.")
        assets = [("", "Seçilmedi")]
        assets += [(f"currency:{code}", f"{code} döviz") for code in ASSET_CURRENCIES if code != currency]
        assets += [("gold:gram", "Gram altın"), ("gold:ceyrek", "Çeyrek altın"),
                   ("gold:yarim", "Yarım altın"), ("gold:tam", "Tam altın")]
        for n in range(1, HOLDING_ROWS + 1):
            self.fields[f"asset_{n}"] = forms.ChoiceField(
                label="Varlık", required=False, choices=assets,
                widget=forms.Select(attrs={"data-holding-asset": ""}),
            )
            self.fields[f"karat_{n}"] = forms.TypedChoiceField(
                label="Ayar", required=False, coerce=int, empty_value=0, initial=22,
                choices=[(k, f"{k} ayar") for k in COIN_KARATS],
                widget=forms.Select(attrs={"data-holding-karat": ""}),
            )
            self.fields[f"mode_{n}"] = forms.ChoiceField(
                label="İşlem", required=False, initial="add",
                choices=[("add", "Üstüne ekle"), ("set", "Yeni toplam")],
            )
            self.fields[f"quantity_{n}"] = forms.CharField(
                label="Miktar", required=False, max_length=64,
                widget=forms.TextInput(attrs={
                    "inputmode": "decimal", "autocomplete": "off", "data-holding-quantity": "",
                }),
            )

    @property
    def rows(self):
        return [(n, self[f"asset_{n}"], self[f"karat_{n}"], self[f"mode_{n}"], self[f"quantity_{n}"])
                for n in range(1, HOLDING_ROWS + 1)]

    def clean_cash(self):
        value = self.cleaned_data["cash"]
        if not value:
            return None
        try:
            parse_money_minor(value, self.currency)
        except ValueError:
            raise forms.ValidationError(
                "Sıfır veya pozitif bir tutar girin; ondalık için nokta kullanın, virgül kullanmayın.") from None
        return value

    def clean(self):
        data = super().clean()
        holdings, seen = [], []
        for n in range(1, HOLDING_ROWS + 1):
            choice, quantity = data.get(f"asset_{n}"), data.get(f"quantity_{n}")
            if choice not in ("gold:ceyrek", "gold:yarim", "gold:tam"):
                self._errors.pop(f"karat_{n}", None)
                data.pop(f"karat_{n}", None)
            if not choice and not quantity:
                self._errors.pop(f"mode_{n}", None)
                data.pop(f"mode_{n}", None)
                continue
            if not choice:
                if f"asset_{n}" not in self.errors:
                    self.add_error(f"asset_{n}", "Miktarın hangi varlığa ait olduğunu seçin.")
                continue
            if not quantity:
                if f"quantity_{n}" not in self.errors:
                    self.add_error(f"quantity_{n}", "Miktar girin (varlık kalmadıysa Yeni toplam seçip 0).")
                continue
            if f"mode_{n}" in self.errors:
                continue
            try:
                parse_quantity(quantity)
            except ValueError:
                self.add_error(f"quantity_{n}",
                               "Sıfır veya pozitif bir miktar girin; nokta kullanın, en fazla 8 ondalık basamak.")
                continue
            kind, code = choice.split(":")
            if kind == "currency":
                asset = {"kind": kind, "currency": code}
            else:
                asset = {"kind": kind, "unit": code, "karat": 0 if code == "gram" else data.get(f"karat_{n}", 0)}
                if code != "gram" and not asset["karat"]:
                    self.add_error(f"karat_{n}", "Ayar seçin.")
                    continue
            if asset in seen:
                self.add_error(f"asset_{n}", "Bu varlığı yalnızca bir satırda girin.")
                continue
            seen.append(asset)
            holdings.append((asset, quantity, data.get(f"mode_{n}") or "add"))
        if not self.errors and data.get("cash") is None and not holdings:
            raise forms.ValidationError("Nakit bakiyesi veya en az bir varlık miktarı girin.")
        data["holdings"] = holdings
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
