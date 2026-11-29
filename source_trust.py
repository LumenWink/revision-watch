"""Optional offline publisher authentication. Policy, not MACs, permits writes."""
from dataclasses import dataclass
from hashlib import sha256
import hmac
import re
import time

MARKER = b"Revision-Watch-MAC-v1: "
KEY_BYTES = 32
ISSUED_REVISION = "issued_deadline_revision"
INFORMATIONAL = "informational"
PURPOSES = {ISSUED_REVISION, INFORMATIONAL}
MAX_HEADER_BYTES = len(MARKER) + 10 + 1 + max(map(len, PURPOSES)) + 1 + 64 + 1


@dataclass(frozen=True)
class VerifiedNotice:
    body: bytes | None
    reason: str
    expires_at: int | None = None
    purpose: str | None = None


def fingerprint(key):
    if len(key) != KEY_BYTES:
        raise ValueError("Use one externally generated 32-byte binary publisher key.")
    return sha256(key).hexdigest()


def tag(key, source, expiry, purpose, document):
    fingerprint(key)
    source = source.encode("utf-8")
    message = b"\0".join((b"revision-watch/intake/v1", source, expiry, purpose, document))
    return hmac.digest(key, message, "sha256").hex().encode("ascii")


def seal(key, source, document, *, valid_until, purpose):
    """Producer-side helper; purpose is declared by the publisher, not document text."""
    if type(valid_until) is not int or not 1_000_000_000 <= valid_until <= 9_999_999_999:
        raise ValueError("Supply the validity deadline as integer Unix seconds.")
    if purpose not in PURPOSES:
        raise ValueError("Supply a supported publisher purpose explicitly.")
    expiry = str(valid_until).encode("ascii")
    kind = purpose.encode("ascii")
    mac = tag(key, source, expiry, kind, document)
    return MARKER + b":".join((expiry, kind, mac)) + b"\n" + document


def unseal(raw, key, authorized_source, *, now=None):
    """Check exact bytes, logical source, stated purpose and deadline of this envelope."""
    header, sep, body = raw.partition(b"\n")
    if not sep or not header.startswith(MARKER):
        return VerifiedNotice(None, "source_authentication_required")
    fields = header[len(MARKER):].split(b":")
    if len(fields) != 3:
        return VerifiedNotice(None, "source_signature_invalid")
    expiry, kind, presented = fields
    if not (re.fullmatch(rb"[1-9][0-9]{9}", expiry)
            and re.fullmatch(rb"[a-z_]{1,32}", kind)
            and re.fullmatch(rb"[0-9a-f]{64}", presented)):
        return VerifiedNotice(None, "source_signature_invalid")
    if not hmac.compare_digest(presented, tag(key, authorized_source, expiry, kind, body)):
        return VerifiedNotice(None, "source_signature_invalid")
    purpose, expires = kind.decode("ascii"), int(expiry)
    if (time.time() if now is None else now) >= expires:
        return VerifiedNotice(None, "authenticated_notice_expired", expires, purpose)
    return VerifiedNotice(body, "publisher_mac_verified", expires, purpose)
