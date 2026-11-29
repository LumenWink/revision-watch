"""Separate bounded publisher-finality credential, not a signature inferred from prose."""

import base64
from dataclasses import dataclass
from hashlib import sha256
import hmac
import json
import re
import time

MARKER = b"Revision-Watch-Finality-v1: "
DOMAIN = b"revision-watch/operative-schedule/v1\x00"
MAX_HEADER_BYTES = 1024
_FIELDS = frozenset(("project","field","body_sha256","old","new","revision","operative",
                     "effective_at","expires_at","advance_nonce"))
_ID = re.compile(r"[0-9a-f]{32}")
_HASH = re.compile(r"[0-9a-f]{64}")
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+00:00")


def _shape(s):
    return (type(s) is dict and s.keys() == _FIELDS
            and all(type(s[x]) is str and _ID.fullmatch(s[x]) for x in ("project","field"))
            and type(s["body_sha256"]) is str and bool(_HASH.fullmatch(s["body_sha256"]))
            and all(type(s[x]) is str and _TIME.fullmatch(s[x]) for x in ("old","new"))
            and type(s["revision"]) is int and 1 <= s["revision"] < 2**53
            and type(s["operative"]) is bool
            and all(type(s[x]) is int and 10**9 <= s[x] < 10**10 for x in ("effective_at","expires_at"))
            and s["effective_at"] < s["expires_at"]
            and (s["advance_nonce"] is None or
                 (type(s["advance_nonce"]) is str and bool(_ID.fullmatch(s["advance_nonce"])))))


def _encode(s):
    return json.dumps(s, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def wrap(key, statement, envelope):
    """Producer must independently establish finality; this function never does."""
    if type(key) is not bytes or len(key) != 32 or not _shape(statement):
        raise ValueError("Invalid finality key or structured statement.")
    payload = _encode(statement)
    encoded = base64.urlsafe_b64encode(payload).rstrip(b"=")
    line = MARKER + encoded + b"." + hmac.digest(key, DOMAIN + payload, "sha256").hex().encode()
    if len(line) + 1 > MAX_HEADER_BYTES:
        raise ValueError("Finality header is too long.")
    return line + b"\n" + envelope


def split(envelope):
    if not envelope or not envelope.startswith(MARKER):
        return None, envelope or b""
    line, nl, inner = envelope.partition(b"\n")
    if not nl or len(line) + 1 > MAX_HEADER_BYTES:
        return b"", inner
    return line[len(MARKER):], inner


def attestation_digest(envelope):
    header,_=split(envelope)
    if not header:
        raise ValueError("No attestation header.")
    return sha256(MARKER+header).hexdigest()


def verify(key, header, body, project, field, baseline, revision, *, now=None):
    """Return authenticated immutable claims; compare parsed dates separately."""
    if header is None:
        return None, "finality_attestation_required"
    if key is None:
        return None, "finality_credential_not_enrolled"
    data, dot, signature = header.partition(b".")
    if not dot or not re.fullmatch(rb"[A-Za-z0-9_-]+", data) or not re.fullmatch(rb"[0-9a-f]{64}",signature):
        return None, "finality_signature_invalid"
    try:
        payload = base64.b64decode(data + b"=" * (-len(data) % 4), altchars=b"-_", validate=True)
        if base64.urlsafe_b64encode(payload).rstrip(b"=") != data:
            return None, "finality_signature_invalid"
        if not hmac.compare_digest(signature, hmac.digest(key, DOMAIN+payload,"sha256").hex().encode()):
            return None, "finality_signature_invalid"
        s = json.loads(payload)
        if not _shape(s) or _encode(s) != payload:
            return None, "finality_statement_invalid"
    except (ValueError, RecursionError, UnicodeError):
        return None, "finality_statement_invalid"
    if (s["project"],s["field"],s["body_sha256"]) != (project,field,sha256(body).hexdigest()):
        return None, "finality_scope_or_body_mismatch"
    if (s["old"],s["revision"]) != (baseline,revision):
        return None, "finality_baseline_mismatch"
    if not s["operative"]:
        return None, "finality_marked_nonoperative"
    current = time.time() if now is None else now
    if current < s["effective_at"]:
        return None, "finality_not_yet_effective"
    if current >= s["expires_at"]:
        return None, "finality_attestation_expired"
    return s, "finality_verified"


def read_private_file(path, limit, *, secret=False):
    import os
    import stat
    fd = os.open(path, os.O_NOFOLLOW | os.O_NONBLOCK | os.O_RDONLY)
    with os.fdopen(fd, "rb") as stream:
        mode = os.fstat(stream.fileno()).st_mode
        if not stat.S_ISREG(mode) or (secret and mode & 0o077):
            raise ValueError("Use a regular input file; secret keyfiles must be private (0600).")
        data = stream.read(limit+1)
    if not data or len(data)>limit:
        raise ValueError("Invalid input file size.")
    return data


def main():
    import argparse
    import sys
    from source_trust import MARKER as SOURCE, MAX_HEADER_BYTES as SOURCE_CAP
    from policy import MAX_SOURCE_BYTES, timestamp

    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keyfile",required=True)
    ap.add_argument("--envelope",required=True,help="Existing source-MAC envelope; unchanged on output.")
    for name in ("project","field","old","new"):
        ap.add_argument("--"+name,required=True)
    for name in ("revision","effective-at","expires-at"):
        ap.add_argument("--"+name,type=int,required=True)
    ap.add_argument("--advance-nonce")
    ap.add_argument("--confirm-operative",action="store_true",required=True,
                    help="Attest an already operative, publisher-approved change; never infer from prose.")
    args=ap.parse_args()
    try:
        source=read_private_file(args.envelope,MAX_SOURCE_BYTES+SOURCE_CAP)
        prefix,sep,body=source.partition(b"\n")
        if not sep or not prefix.startswith(SOURCE) or not body or len(body)>MAX_SOURCE_BYTES:
            raise ValueError("A source-signed envelope with a nonempty notice is required.")
        statement=dict(project=args.project,field=args.field,body_sha256=sha256(body).hexdigest(),
                       old=timestamp(args.old).isoformat(),new=timestamp(args.new).isoformat(),
                       revision=args.revision,operative=args.confirm_operative,effective_at=args.effective_at,
                       expires_at=args.expires_at,advance_nonce=args.advance_nonce)
        sys.stdout.buffer.write(wrap(read_private_file(args.keyfile,32,secret=True),statement,source))
    except (OSError, ValueError) as exc:
        ap.error(str(exc))


if __name__=="__main__":
    main()
