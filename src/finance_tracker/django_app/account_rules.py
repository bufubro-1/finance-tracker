"""Exact rules for synthetic single-unit openings; no ORM, UI, clocks or network."""

from decimal import Decimal, localcontext
import re
import unicodedata

from finance_tracker.finance_rules import parse_decimal


SUPPORTED_CURRENCIES = ("TRY", "USD", "EUR")
DEFAULT_REPORTING_CURRENCY = "USD"
DEFAULT_TIMEZONE = "Europe/Istanbul"
PROTOTYPE_SCALE = 2
ACCOUNT_UNITS = {"TRY": "TL", "USD": "USD", "EUR": "EUR", "gold": "Gram altın"}
WEEKDAY_LABELS = {
    1: "Pazartesi",
    2: "Salı",
    3: "Çarşamba",
    4: "Perşembe",
    5: "Cuma",
    6: "Cumartesi",
    7: "Pazar",
}
MAX_MINOR = 2**63 - 1
MAX_NAME_LENGTH = 100
MAX_QUANTITY = Decimal("1e30")  # first value that no longer fits NUMERIC(38, 8)


def clean_account_name(value):
    if not isinstance(value, str):
        raise ValueError("Bir hesap adı girin.")
    name = unicodedata.normalize("NFKC", value).strip()
    if not name or len(name) > MAX_NAME_LENGTH:
        raise ValueError("1 ile 100 karakter arasında bir hesap adı girin.")
    if any(unicodedata.category(char).startswith("C") for char in name):
        raise ValueError("Hesap adı kontrol karakteri veya görünmez karakter içeremez.")
    return name


def account_name_key(name):
    return clean_account_name(name).casefold()


def _clean_name(value, noun):
    if not isinstance(value, str):
        raise ValueError(f"Bir {noun} adı girin.")
    name = value.strip()
    if not name or len(name) > MAX_NAME_LENGTH:
        raise ValueError(f"1 ile 100 karakter arasında bir {noun} adı girin.")
    if any(unicodedata.category(char).startswith("C") for char in name):
        raise ValueError(f"{noun.capitalize()} adı kontrol karakteri veya görünmez karakter içeremez.")
    return name


def clean_flow_name(value):
    return _clean_name(value, "akış")


def clean_goal_name(value):
    return _clean_name(value, "hedef")


def validate_currency(value):
    if type(value) is not str or value not in SUPPORTED_CURRENCIES:
        raise ValueError("Geçerli bir raporlama para birimi seçin (TRY, USD veya EUR).")
    return value


def validate_unit(value):
    if type(value) is not str or value not in ACCOUNT_UNITS:
        raise ValueError("Geçerli bir birim seçin (TL, USD, EUR veya Gram altın).")
    return value


def parse_opening_balance(value):
    """Reject excess digits rather than rounding; floats are never accepted."""
    if (not isinstance(value, str) or len(value) > 64
            or not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value.strip())):
        raise ValueError("Sıfır veya pozitif bir tutar girin. Ondalık ayırıcı olarak nokta ve en fazla 2 ondalık basamak kullanın (örnek: 1000.00).")
    with localcontext() as context:
        context.prec = 80
        amount = Decimal(value.strip())
        minor = amount * 100
        if minor > MAX_MINOR:
            raise ValueError("Açılış bakiyesi en fazla 92,233,720,368,547,758.07 olabilir.")
        return int(minor)


def format_minor(value):
    if type(value) is not int or value < 0:
        raise ValueError("Expected a nonnegative integer balance.")
    whole, fraction = divmod(value, 100)
    return f"{whole:,}.{fraction:02d}"


def parse_quantity(value):
    """Exact holding quantity: nonnegative, at most 8 fractional digits, fits the column."""
    quantity = parse_decimal(value)
    if quantity >= MAX_QUANTITY:
        raise ValueError("Quantity is too large.")
    return quantity


def quantity_text(value):
    """Canonical text without trailing zeros; string work only, so no context can round it."""
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text
