"""Fail checks when the WebAuthn relying party is unusable (DEC-034)."""

from django.apps import AppConfig
from django.conf import settings
from django.core import checks

from ..configuration import relying_party_matches


def check_relying_party(app_configs, **kwargs):
    if relying_party_matches(settings.WEBAUTHN_RP_ID, settings.WEBAUTHN_ORIGIN):
        return []
    return [checks.Error(
        "WEBAUTHN_RP_ID and WEBAUTHN_ORIGIN must name one relying party: an HTTPS origin whose host "
        "is the RP ID or a subdomain of it (HTTP only for localhost). See docs/SETUP.md.",
        id="identity.E001",
    )]


class IdentityConfig(AppConfig):
    name = "finance_tracker.django_app.identity"

    def ready(self):
        checks.register(check_relying_party)
