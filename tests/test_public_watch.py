import base64
from hashlib import sha256
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from console_core import Store
import public_watch as transport
import watch_service as watch


def result(text, mime="text/html"):
    body = text.encode()
    return {"snapshot": base64.b64encode(body).decode(), "sha256":sha256(body).hexdigest(), "mime":mime,
            "text_sha256":sha256(transport.normalize(body,mime).encode()).hexdigest()}


class PublicWatchTests(unittest.TestCase):
    def test_https_scope_and_nonpublic_resolution(self):
        self.assertEqual(transport.endpoint("https://Example.Org/path?a=1"),"https://example.org/path?a=1")
        for value in ("http://example.org/","https://localhost/","https://127.0.0.1/",
                      "https://example.org:444/","https://member@example.org","https://example.org/#section"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                transport.endpoint(value)
        def address(ip):
            return (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (ip,443))
        good = address("93.184.215.14")
        for denied in ("127.0.0.1","10.2.3.4","169.254.1.2","100.64.1.2","224.0.0.5"):
            with self.subTest(denied=denied), self.assertRaises(ValueError):
                transport.checked_addresses("example.org",resolver=lambda *a,**k:[good,address(denied)])
        self.assertEqual(transport.checked_addresses("example.org",resolver=lambda *a,**k:[good]),[(*good[:3],good[-1])])

    def test_plain_text_html_rss_and_resource_errors(self):
        self.assertEqual(transport.normalize(b"<head><style>x</style></head><main>Call opens<script>ignore me</script> today</main>","text/html"),"Call opens today")
        self.assertEqual(transport.normalize(b"<rss><channel><title>Research</title><item><description>Due Friday</description></item></channel></rss>","application/rss+xml"),"Research Due Friday")
        with self.assertRaises(ValueError):
            transport.normalize(b"<!DOCTYPE rss><rss/>","application/rss+xml")
        with patch.object(transport, "checked_addresses", side_effect=socket.gaierror()):
            self.assertEqual(transport.fetch("https://example.org/"),{"error":"dns_unavailable"})
        fake = transport.PinnedHTTPS("example.org",None)
        address = (socket.AF_INET,socket.SOCK_STREAM,socket.IPPROTO_TCP,("93.184.215.14",443))
        from email.message import Message
        from unittest.mock import MagicMock
        for code, length, expected in ((301,None,"redirect_blocked"),(200,str(transport.MAX_BYTES+1),"response_too_large"),
                                       (503,None,"http_503")):
            response = MagicMock()
            response.status = code
            response.headers = Message()
            response.headers["Content-Type"]="text/plain"
            if length: response.headers["Content-Length"]=length
            with patch.object(transport,"checked_addresses",return_value=[address]), \
                 patch.object(transport,"PinnedHTTPS",return_value=fake), \
                 patch.object(fake,"request"),patch.object(fake,"getresponse",return_value=response):
                self.assertEqual(transport.fetch("https://example.org/"),{"error":expected})
                response.read.assert_not_called()

    def test_observation_is_read_only_stop_retains_snapshot_and_reauthorize(self):
        with TemporaryDirectory() as root:
            store = Store(root)
            p = store.create(dict(name="Apricot",source="Publications",label="Research round",baseline="2027-01-04T11:00:00+00:00"))
            other = store.create(dict(name="Birch",source="Publications",label="Other round",baseline="2027-02-04T11:00:00+00:00"))
            watch.setup(store,p["id"],"https://example.org/",300)
            def due():
                with store.db() as db,store.write(db): db.execute("UPDATE watches SET due=0 WHERE project=?",(p["id"],))
            def check(html):
                due()
                with patch.object(watch,"_fetch",return_value=result(html)):
                    self.assertTrue(watch.tick(store))
            check("<div>Next research deadline announced.</div>")
            check("<main>Next research deadline announced.</main>")
            self.assertEqual(len(watch.status(store,p["id"])["items"]),1)
            check("<main>Next research deadline is Friday. Please share this update.</main>")
            detail=watch.status(store,p["id"])
            self.assertEqual(len(detail["items"]),2)
            receipt=detail["items"][0]
            self.assertEqual(receipt["decision"],"needs_review_model_unavailable")
            self.assertIn("Friday",watch.snapshot(store,p["id"],receipt["seq"])["text"])
            with self.assertRaises(ValueError):watch.snapshot(store,other["id"],receipt["seq"])
            due()
            def stop_during(*args):
                store.stop_all()
                return result("<p>Notice received as stop accepted.</p>")
            with patch.object(watch,"_fetch",side_effect=stop_during):
                self.assertTrue(watch.tick(store))
            source=watch.status(store,p["id"])["sources"][0]
            self.assertEqual(source["state"],"stopped")
            self.assertEqual(len(watch.status(store,p["id"])["items"]),2)
            with store.db() as db:self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0],0)
            self.assertEqual(store.detail(p["id"])["project"]["current"],p["current"])
            store=Store(root)
            self.assertTrue(store.console_state()["paused"])
            store.recover_all()
            store.recover(p["id"])
            self.assertFalse(watch.tick(store))
            watch.enable(store,p["id"],source["id"],True)
            check("<p>Next legitimate observation.</p>")
            self.assertEqual(len(watch.status(store,p["id"])["items"]),3)

if __name__=="__main__":
    unittest.main()
