"""The only module that imports py_webauthn (3.x); every rejected input is one WebAuthnError."""

import json

from django.conf import settings
from webauthn import (
    generate_authentication_options, generate_registration_options, options_to_json,
    verify_authentication_response, verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import PublicKeyCredentialDescriptor

MAX_CREDENTIAL_ID = 1364  # Base64url length of the 1023-byte WebAuthn maximum.


class WebAuthnError(Exception):
    """Carries nothing: library messages may quote the submitted response."""


def _descriptors(credential_ids):
    return [PublicKeyCredentialDescriptor(id=base64url_to_bytes(value)) for value in credential_ids]


def _offer(options):
    payload = json.loads(options_to_json(options))
    return payload, payload["challenge"]


def registration_options(user, existing_ids):
    """Return (browser options, challenge) for a new key."""
    return _offer(generate_registration_options(
        rp_id=settings.WEBAUTHN_RP_ID, rp_name="Finance Tracker",
        user_id=str(user.pk).encode(), user_name=user.email,
        exclude_credentials=_descriptors(existing_ids),
    ))


def authentication_options(credential_ids):
    """Return (browser options, challenge) limited to one user's keys."""
    return _offer(generate_authentication_options(
        rp_id=settings.WEBAUTHN_RP_ID, allow_credentials=_descriptors(credential_ids),
    ))


def credential_id(response):
    try:
        value = json.loads(response)["id"]
        if not isinstance(value, str) or not 0 < len(value) <= MAX_CREDENTIAL_ID:
            raise ValueError
    except Exception:  # Untrusted input: any parsing failure is a rejection.
        raise WebAuthnError from None
    return value


def verify_registration(response, challenge):
    """Return (credential id, public key, sign count)."""
    try:
        verified = verify_registration_response(
            credential=response, expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=settings.WEBAUTHN_RP_ID, expected_origin=settings.WEBAUTHN_ORIGIN,
        )
        value = bytes_to_base64url(verified.credential_id)
        if len(value) > MAX_CREDENTIAL_ID:
            raise ValueError
    except Exception:  # Fail closed on anything the library raises for untrusted input.
        raise WebAuthnError from None
    return value, verified.credential_public_key, verified.sign_count


def verify_authentication(response, challenge, public_key, sign_count):
    """Return the authenticator's new sign count."""
    try:
        return verify_authentication_response(
            credential=response, expected_challenge=base64url_to_bytes(challenge),
            expected_rp_id=settings.WEBAUTHN_RP_ID, expected_origin=settings.WEBAUTHN_ORIGIN,
            credential_public_key=public_key, credential_current_sign_count=sign_count,
        ).new_sign_count
    except Exception:
        raise WebAuthnError from None
