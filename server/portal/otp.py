"""Local TOTP, encrypted shared secrets, hashed single-use recovery codes."""
import base64
import hashlib
import hmac
import secrets
from urllib.parse import quote, urlencode
from cryptography.fernet import Fernet
from django.conf import settings
from django_otp.oath import hotp


def derived_key(purpose):
    return hmac.digest(settings.SECRET_KEY.encode(), ('plx-v025:' + purpose).encode(), 'sha256')


def cipher():
    return Fernet(base64.urlsafe_b64encode(derived_key('totp-encryption')))


def digest(purpose, user_id, value):
    return hmac.new(derived_key(purpose), f'{user_id}:{value}'.encode(), hashlib.sha256).hexdigest()


def new_secret():
    return cipher().encrypt(secrets.token_bytes(20)).decode()


def secret_bytes(state):
    return cipher().decrypt(state.otp_secret.encode())


def provisioning_uri(state, username):
    encoded = base64.b32encode(secret_bytes(state)).decode().rstrip('=')
    return 'otpauth://totp/' + quote('PLX:' + username, safe='') + '?' + urlencode({'secret': encoded, 'issuer': 'PLX', 'algorithm': 'SHA1', 'digits': 6, 'period': 30})


def check_totp(state, value, now):
    if len(value) != 6 or not value.isascii() or not value.isdigit():
        return False
    key = secret_bytes(state)
    current = now // 30
    for step in (current, current - 1, current + 1):
        if step > state.otp_last_step and hmac.compare_digest(f'{hotp(key, step):06d}', value):
            state.otp_last_step = step
            return True
    return False


def make_recovery(state):
    codes = [secrets.token_hex(16) for _ in range(10)]
    state.recovery_hashes = [digest('recovery', state.user_id, code) for code in codes]
    return codes


def consume_recovery(state, value):
    if len(value) != 32:
        return False
    hashed = digest('recovery', state.user_id, value.lower())
    for stored in state.recovery_hashes:
        if hmac.compare_digest(stored, hashed):
            state.recovery_hashes.remove(stored)
            return True
    return False
