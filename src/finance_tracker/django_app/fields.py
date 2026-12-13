"""Exact quantity column: SQLite's DECIMAL affinity stores a binary float, so keep the text there."""

from decimal import Decimal

from django.db import models


class ExactDecimalField(models.DecimalField):
    # A different internal type also skips Django's float-based SQLite decimal converter.
    # SQLite compares the text, so never order or filter by size in SQL (>= 0 is safe).
    def get_internal_type(self):
        return "ExactDecimalField"

    def db_type(self, connection):
        if connection.vendor == "sqlite":
            return "text"
        return f"numeric({self.max_digits}, {self.decimal_places})"

    def get_db_prep_value(self, value, connection, prepared=False):
        value = super().get_db_prep_value(value, connection, prepared)
        if connection.vendor == "sqlite" and isinstance(value, Decimal):
            return format(value, "f")  # str() would write exponents such as 1E-8 into the text column
        return value

    def from_db_value(self, value, expression, connection):
        return None if value is None else Decimal(value)
