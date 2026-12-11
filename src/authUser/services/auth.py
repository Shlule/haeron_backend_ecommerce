from django.contrib.auth import authenticate
from django.db.models import Q
from ..services.mfa.mfa_policy import get_mfa_status
from ..services.mfa.mfa_challenge import create_mfa_challenge
from ..services.mfa.mfa_states import MFAStatus
from .tokens import generate_tokens
from . import attempts
from authUser.models import User


from dataclasses import dataclass


@dataclass
class LoginResult:
    user: object | None = None
    access: str | None = None
    refresh: str | None = None

    mfa_required: bool = False
    action: str | None = None
    challenge: str | None = None


def authenticate_user(identifier, password):
    # counted on what is typed too : an unknown address gets locked the same way, so the answers never tell
    # whether an account exists (same message, same lock, about the same time)
    typed_key = f"login_failed:{(identifier or '').strip().lower()}"
    attempts.check(typed_key)
    try:
        user = User.objects.get(Q(username=identifier) | Q(email=identifier))
    except User.DoesNotExist:
        User().set_password(password)  # hashing takes the time a real check would take
        attempts.failed(typed_key)
        return None

    # and per account : by e-mail or username, it is the same account
    key = f"login_failed:{user.pk}"
    attempts.check(key)

    user = authenticate(username=user.username, password=password)

    if not user:
        attempts.failed(key)
        attempts.failed(typed_key)
        return None
    attempts.reset(key)
    attempts.reset(typed_key)

    if not user.emailaddress_set.filter(verified=True).exists():
        raise ValueError("please verified Email")

    return user


def login_user(identifier, password):

    user = authenticate_user(identifier, password)

    if not user:
        raise Exception("Invalid credentials")

    mfa_status = get_mfa_status(user)

    if mfa_status == MFAStatus.NOT_REQUIRED:
        tokens = generate_tokens(user)

        return LoginResult(user=user, access=tokens["access"], refresh=tokens["refresh"])

    if mfa_status == MFAStatus.SETUP_REQUIRED:
        return mfa_setup_required(user)

    if mfa_status == MFAStatus.REQUIRED:
        return mfa_verification_required(user)


def mfa_setup_required(user):
    challenge = create_mfa_challenge(user)

    return LoginResult(user=user, mfa_required=True, action="setup", challenge=challenge)


def mfa_verification_required(user):

    challenge = create_mfa_challenge(user)

    return LoginResult(
        user=user,
        mfa_required=True,
        action="verify",
        challenge=challenge,
    )
