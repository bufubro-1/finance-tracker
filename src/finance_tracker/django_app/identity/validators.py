"""Django's password validators with the interface's "şifre" wording (DEC-031)."""

from django.contrib.auth import password_validation as base


class UserAttributeSimilarityValidator(base.UserAttributeSimilarityValidator):
    def get_error_message(self):
        return "Şifre kişisel bilgilerinize çok benziyor."

    def get_help_text(self):
        return "Şifreniz kişisel bilgilerinize çok benzememeli."


class MinimumLengthValidator(base.MinimumLengthValidator):
    def get_error_message(self):
        return f"Şifre çok kısa. En az {self.min_length} karakter olmalı."

    def get_help_text(self):
        return f"Şifreniz en az {self.min_length} karakter olmalı."


class CommonPasswordValidator(base.CommonPasswordValidator):
    def get_error_message(self):
        return "Bu şifre çok yaygın."

    def get_help_text(self):
        return "Şifreniz yaygın kullanılan bir şifre olmamalı."


class NumericPasswordValidator(base.NumericPasswordValidator):
    def get_error_message(self):
        return "Şifre yalnızca rakamlardan oluşamaz."

    def get_help_text(self):
        return "Şifreniz yalnızca rakamlardan oluşmamalı."
