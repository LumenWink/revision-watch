"""Optional offline publisher authentication. Policy, not MACs, permits writes."""
from hashlib import sha256
import hmac
import re
import time

MARKER = b"Revision-Watch-MAC-v1: "
KEY_BYTES = 32


def fingerprint(key):
    if len(key) != KEY_BYTES:
        raise ValueError("Use one externally generated 32-byte binary publisher key.")
    return sha256(key).hexdigest()


def tag(key, source, valid_until, document):
    fingerprint(key)
    source = source.encode("utf-8")
    return hmac.digest(key, b"revision-watch/intake/v1\0" + source + b"\0" + valid_until + b"\0" + document, "sha256").hex().encode("ascii")


def seal(key, source, document, *, valid_until):
    """Producer-side helper: the publisher already has the operator-pinned key."""
    if type(valid_until) is not int or not 1_000_000_000 <= valid_until <= 9_999_999_999:
        raise ValueError("Supply the validity deadline as integer Unix seconds.")
    expiry = str(valid_until).encode("ascii")
    return MARKER + expiry + b":" + tag(key, source, expiry, document) + b"\n" + document


def unseal(raw, key, authorized_source, *, now=None):
    """Authenticate exact document bytes plus the configured logical source."""
    header, sep, body = raw.partition(b"\n")
    if not sep or not header.startswith(MARKER):
        return None, "source_authentication_required"
    expiry, delimiter, presented = header[len(MARKER):].partition(b":")
    if not delimiter or not re.fullmatch(rb"[1-9][0-9]{9}", expiry) or not re.fullmatch(rb"[0-9a-f]{64}", presented):
        return None, "source_signature_invalid"
    if not hmac.compare_digest(presented, tag(key, authorized_source, expiry, body)):
        return None, "source_signature_invalid"
    if (time.time() if now is None else now) >= int(expiry):
        return None, "authenticated_notice_expired"
    return body, "publisher_mac_verified"
