"""The project user, invitations, Admin MFA and auth throttle counters; no financial models."""

from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models.functions import Lower


class UserManager(BaseUserManager):
    use_in_migrations = True

    @classmethod
    def normalize_email(cls, email):
        return super().normalize_email(email).strip().lower()

    def create_user(self, email, password=None, **extra_fields):
        if not email or not email.strip():
            raise ValueError("Email is required.")
        user = self.model(email=self.normalize_email(email), **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, *args, **kwargs):
        raise ValueError("Application Admin is not a Django superuser; provisioning is deferred.")


class User(AbstractUser):
    username = None
    email = models.EmailField(unique=True)
    email_verified = models.BooleanField(default=False)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []
    objects = UserManager()

    class Meta:
        constraints = [models.UniqueConstraint(Lower("email"), name="identity_user_email_ci_unique")]

    def clean(self):
        super().clean()
        self.email = type(self).objects.normalize_email(self.email)

    def save(self, *args, **kwargs):
        self.email = type(self).objects.normalize_email(self.email)
        super().save(*args, **kwargs)


class Invitation(models.Model):
    email = models.EmailField()
    token_hash = models.CharField(max_length=64, unique=True)  # SHA-256; the raw token is never stored.
    created_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    accepted_user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL)


class AdminCredential(models.Model):
    """One WebAuthn key of the Admin (DEC-034); holds public material only."""

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="admin_credentials")
    credential_id = models.CharField(max_length=1364, unique=True)  # Base64url of at most 1023 bytes.
    public_key = models.BinaryField()
    sign_count = models.PositiveBigIntegerField(default=0)  # Unsigned 32-bit; synced passkeys stay at 0.
    nickname = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField()
    last_used_at = models.DateTimeField(null=True, blank=True)


class AdminEnrollmentCode(models.Model):
    """The one live operator-issued code; issuing replaces it and enrollment deletes it."""

    user = models.OneToOneField(User, on_delete=models.CASCADE)
    code_hash = models.CharField(max_length=64)  # SHA-256; the raw code is never stored.
    expires_at = models.DateTimeField()


class AuthThrottle(models.Model):
    key = models.CharField(max_length=64, unique=True)  # SHA-256: a throttle's scope and identity, or a named lock.
    window_start = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)
