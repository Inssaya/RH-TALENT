import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from .config import get_settings

_ph = PasswordHasher()
COOKIE = "tm_session"


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, password)
    except (VerifyMismatchError, Exception):
        return False


def session_version(user) -> int:
    """Changes whenever the password changes or is reset: every session issued before is then refused."""
    return int(user.password_changed_at.timestamp() * 1000) if user.password_changed_at else 0


def create_session(user) -> str:
    s = get_settings()
    exp = datetime.now(UTC) + timedelta(minutes=s.session_minutes)
    return jwt.encode({"sub": str(user.id), "pwv": session_version(user), "exp": exp}, s.secret_key, algorithm="HS256")


def read_session(token: str) -> tuple[str, int] | None:
    """Return (user id, password version the session was issued under)."""
    try:
        claims = jwt.decode(token, get_settings().secret_key, algorithms=["HS256"])
        return claims["sub"], int(claims.get("pwv", 0))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def new_token() -> tuple[str, str]:
    """Return (token to send to the user, hash to store)."""
    token = secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


VERIFY_DAYS = 7


def _verify_sig(user_id: str, email: str, exp: int) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, f"verify:{user_id}:{email}:{exp}".encode(), hashlib.sha256).hexdigest()[:40]


def make_verify_token(user_id, email: str, days: int = VERIFY_DAYS) -> str:
    """Signed, expiring e-mail verification token: "<user id>.<expiry>.<HMAC>". The e-mail address is part
    of the signature, so changing the address invalidates old links. Nothing is stored."""
    exp = int((datetime.now(UTC) + timedelta(days=days)).timestamp())
    uid = str(user_id)
    return f"{uid}.{exp}.{_verify_sig(uid, email, exp)}"


def read_verify_token(token: str, email_of) -> str | None:
    """Return the user id if the token is valid and unexpired. `email_of(uid)` gives the user's current e-mail."""
    try:
        uid, exp_s, sig = token.split(".")
        exp = int(exp_s)
    except ValueError:
        return None
    if exp < datetime.now(UTC).timestamp():
        return None
    email = email_of(uid)
    if not email or not hmac.compare_digest(sig, _verify_sig(uid, email, exp)):
        return None
    return uid


def _unsub_sig(email: str) -> str:
    key = get_settings().secret_key.encode()
    return hmac.new(key, f"unsubscribe:{email}".encode(), hashlib.sha256).hexdigest()[:32]


def make_unsub_token(email: str) -> str:
    """Signed unsubscribe token "<base64url e-mail>.<HMAC>". It never expires (an old e-mail's link must keep working)
    and stores nothing; it can only be used to opt that one address out."""
    email = email.strip().lower()
    return f"{base64.urlsafe_b64encode(email.encode()).decode().rstrip('=')}.{_unsub_sig(email)}"


def read_unsub_token(token: str) -> str | None:
    try:
        raw, sig = token.split(".", 1)
        email = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)).decode()
    except (ValueError, UnicodeDecodeError):
        return None
    return email if "@" in email and hmac.compare_digest(sig, _unsub_sig(email)) else None
