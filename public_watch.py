"""Bounded public-source evidence. No signing key, business action or execution API."""
import http.client
from html.parser import HTMLParser
from hashlib import sha256
import ipaddress
import json
import re
import socket
import ssl
import sys
from urllib.parse import urlsplit, urlunsplit
from xml.etree import ElementTree as ET

MAX_BYTES = 256 * 1024
MAX_CONTEXT = 2400
SAFE_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?", re.ASCII)
MIME = {"text/plain", "text/html", "application/rss+xml", "application/atom+xml", "application/xml", "text/xml"}


def endpoint(value):
    if not isinstance(value, str) or not 1 <= len(value) <= 2048 or not value.isascii():
        raise ValueError("Enter a public HTTPS address (ASCII, no more than 2048 characters).")
    if any(ord(c) < 33 or ord(c) == 127 for c in value) or "\\" in value or "#" in value:
        raise ValueError("Address may not contain whitespace, a fragment or a backslash.")
    u = urlsplit(value)
    host = u.hostname
    if (u.scheme != "https" or not host or not SAFE_HOST.fullmatch(host)
            or u.netloc.lower() != host or host.split(".")[-1] in {"localhost","local","internal","test","invalid","example","onion","arpa"}):
        raise ValueError("Use an HTTPS hostname, without IP, credentials, or custom port.")
    return urlunsplit(("https", host, u.path or "/", u.query, ""))


def checked_addresses(host, resolver=socket.getaddrinfo):
    records = resolver(host + ".", 443, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    if not records or len(records) > 32:
        raise ValueError("No bounded public DNS response.")
    out = []
    for family, kind, proto, _, sockaddr in records:
        ip = ipaddress.ip_address(sockaddr[0])
        if (family not in (socket.AF_INET, socket.AF_INET6) or not ip.is_global or ip.is_multicast
                or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_unspecified
                or (ip.version == 6 and (ip.ipv4_mapped or ip.sixtofour or ip.teredo
                    or not ip in ipaddress.ip_network("2000::/3") or sockaddr[3]))):
            raise ValueError("DNS returned an address that is not ordinary public unicast.")
        out.append((family, kind, proto, sockaddr))
    return out


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=4, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        family, kind, proto, target = self.address
        raw = socket.socket(family, kind, proto)
        try:
            raw.settimeout(self.timeout)
            raw.connect(target)  # Exact checked address; TLS still verifies configured hostname.
            self.sock = self._context.wrap_socket(raw, server_hostname=self.host)
        except BaseException:
            raw.close()
            raise


class VisibleText(HTMLParser):
    """Keep primary landmark text where present; never interpret active content."""
    IGNORE = {"script","style","noscript","template","svg","head","nav","footer","aside","iframe","form"}
    VOID = {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.skipping = 0
        self.main_depth = 0
        self.chunks, self.primary = [], []

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            return
        block = tag in self.IGNORE or any(k=="hidden" for k,v in attrs)
        primary = tag=="main" or any(k=="role" and v=="main" for k,v in attrs)
        if len(self.stack)>=512:
            raise ValueError("HTML nesting exceeds safe parsing limit.")
        self.stack.append((tag,block,primary))
        self.skipping += block
        self.main_depth += primary

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag,attrs)
        if tag not in self.VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        # Find the last match and close implicit descendants; ignore unmatched closing tags.
        for idx in range(len(self.stack)-1,-1,-1):
            if self.stack[idx][0]==tag:
                for _,block,main in self.stack[idx:]:
                    self.skipping -= block
                    self.main_depth -= main
                del self.stack[idx:]
                break

    def handle_data(self, data):
        if not self.skipping:
            self.chunks.append(data)
            if self.main_depth:
                self.primary.append(data)


def normalize(body, mime):
    text = body.decode("utf-8", errors="strict")
    if "\x00" in text:
        raise ValueError("Binary content is not supported.")
    if mime == "text/html":
        parser = VisibleText()
        parser.feed(text)
        parser.close()
        text = " ".join(parser.primary if any(p.strip() for p in parser.primary) else parser.chunks)
    elif mime != "text/plain":
        if re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I):
            raise ValueError("XML declarations for entities or DTDs are unsupported.")
        tree = ET.fromstring(text)
        fields = {"title", "summary", "description", "updated", "pubdate", "content"}
        text = " ".join(" ".join(node.itertext()) for node in tree.iter()
                        if node.tag.rsplit("}",1)[-1].lower() in fields and not len(node))
    text = " ".join(text.split())
    if not text:
        raise ValueError("No supported visible text was found.")
    return text


def fetch(url):
    url = endpoint(url)
    u = urlsplit(url)
    try:
        addresses = checked_addresses(u.hostname)
    except socket.gaierror:
        return {"error":"dns_unavailable"}
    # No redirects, proxy environment, credentials, cookies or additional embedded requests.
    # Try only the first IPv4 then first IPv6 (if offered), under the parent's wall clock.
    choices = [next((a for a in addresses if a[0] == family), None) for family in (socket.AF_INET,socket.AF_INET6)]
    for address in filter(None, choices):
        connection = PinnedHTTPS(u.hostname,address)
        try:
            connection.request("GET",u.path+("?" + u.query if u.query else ""),
                               headers={"Accept":"text/html, text/plain, application/rss+xml, application/atom+xml, application/xml",
                                        "Accept-Encoding":"identity","User-Agent":"RevisionWatch/5 (public-read-only)","Connection":"close"})
            reply = connection.getresponse()
            if 300 <= reply.status < 400:
                return {"error":"redirect_blocked"}
            if reply.status != 200:
                return {"error":f"http_{reply.status}"}
            cts = reply.headers.get_all("Content-Type", [])
            enc = reply.headers.get_all("Content-Encoding", [])
            lengths = reply.headers.get_all("Content-Length", [])
            transfer = reply.headers.get_all("Transfer-Encoding", [])
            if len(cts) != 1 or len(enc)>1 or (enc and enc[0].lower() != "identity"):
                return {"error":"unsupported_content"}
            if len(lengths)>1 or len(transfer)>1 or (transfer and (lengths or transfer[0].lower() != "chunked")):
                return {"error":"invalid_response_framing"}
            mime = reply.headers.get_content_type()
            if mime not in MIME or reply.headers.get_content_charset("utf-8").lower() not in ("utf-8","utf8","us-ascii","ascii"):
                return {"error":"unsupported_content"}
            if lengths and (not re.fullmatch(r"[0-9]{1,10}",lengths[0]) or int(lengths[0])>MAX_BYTES):
                return {"error":"response_too_large"}
            body = reply.read(MAX_BYTES+1)
            if len(body)>MAX_BYTES:
                return {"error":"response_too_large"}
            if lengths and len(body)!=int(lengths[0]):
                return {"error":"truncated_response"}
            text = normalize(body,mime)
            import base64
            return {"snapshot":base64.b64encode(body).decode("ascii"),"sha256":sha256(body).hexdigest(),
                    "text_sha256":sha256(text.encode()).hexdigest(),"mime":mime}
        except ssl.SSLError:
            return {"error":"tls_verification_failed"}
        except (OSError,http.client.HTTPException):
            continue
        finally:
            connection.close()
    return {"error":"network_unavailable"}


if __name__ == "__main__":
    try:
        result = fetch(sys.argv[1])
    except (ValueError, ET.ParseError, UnicodeError, RecursionError, OSError):
        result = {"error":"source_or_content_rejected"}
    print(json.dumps(result, separators=(",",":")))
