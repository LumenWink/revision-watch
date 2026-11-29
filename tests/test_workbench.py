import base64,csv
from hashlib import sha256
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import patch

from console_core import Store
from public_watch import normalize
import watch_service as watch
from workbench import dates_csv,overview


class Workbench(unittest.TestCase):
    def make(self,store,name,label,date,field="meeting date"):
        return store.create({"name":name,"source":"Operator project","fields":[{"label":label,"baseline":date,"field":field}]})

    def test_agenda_order_counts_readonly_export(self):
        with TemporaryDirectory() as root:
            store=Store(root)
            a=self.make(store,"Workshop","Meeting","2026-12-03T13:00:00+00:00")
            b=self.make(store,"=Research","Panel","2026-12-03T17:00:00+08:00")
            store.submit(a["id"],"Unverified agenda copy.",a["fields"][0]["id"])
            o=overview(store)
            self.assertEqual([x["project_id"] for x in o["dates"]],[b["id"],a["id"]])
            self.assertEqual(o["open_notices"],1)
            self.assertEqual(o["open_observations"],0)
            self.assertFalse(o["recent_changes"])
            export=list(csv.reader(dates_csv(store).decode().splitlines()))
            self.assertEqual(export[1][0],"'=Research")
            self.assertNotIn(b"Unverified",dates_csv(store))
            self.assertEqual(store.detail(a["id"])["project"]["revision"],1)

    def test_poll_backoff_noise_filter_and_explicit_archival(self):
        with TemporaryDirectory() as root:
            store=Store(root)
            a=self.make(store,"Advisory","Technical review","2026-12-12T12:00:00Z")
            b=self.make(store,"Seminar","Panel","2026-12-03T17:00:00Z")
            watch.setup(store,a["id"],"https://example.org/",300)
            def fetch(result):
                with store.db() as db,store.write(db): db.execute("UPDATE watches SET due=0")
                with patch.object(watch,"_fetch",return_value=result): self.assertTrue(watch.tick(store))
                return watch.status(store,a["id"])
            def page(text):
                mime="text/html"; body=text.encode()
                return {"snapshot":base64.b64encode(body).decode(),"mime":mime,"sha256":sha256(body).hexdigest(),
                        "text_sha256":sha256(normalize(body,mime).encode()).hexdigest()}
            status=fetch({"error":"dns_unavailable"})
            first=status["sources"][0]
            second=fetch({"error":"dns_unavailable"})["sources"][0]
            self.assertIn(first["due"]-int(time.time()),range(295,301))
            self.assertIn(second["due"]-int(time.time()),range(595,601))
            self.assertEqual(second["consecutive_failures"],2)
            baseline=fetch(page("<nav>Menu one</nav><main>Technical review dates pending.</main>"))
            self.assertEqual(baseline["sources"][0]["consecutive_failures"],0)
            self.assertEqual(baseline["items"][0]["decision"],"baseline_saved")
            self.assertEqual(len(fetch(page("<nav>New menu</nav><main>Technical review dates pending.</main><aside>New ad</aside>"))["items"]),1)
            status=fetch(page("<main>Technical review moved. See the official schedule.</main>"))
            seq=status["items"][0]["seq"]
            self.assertEqual(overview(store)["open_observations"],1)
            with self.assertRaises(ValueError): watch.resolve(store,b["id"],seq,"recorded")
            watch.resolve(store,a["id"],seq,"recorded","Institution site checked; request a signed revision.")
            self.assertEqual(overview(store)["open_observations"],0)
            archived=watch.status(store,a["id"])["items"][0]
            self.assertEqual(archived["outcome"],"recorded")
            self.assertEqual(archived["sha"],status["items"][0]["sha"])
            with self.assertRaises(RuntimeError): watch.resolve(store,a["id"],seq,"dismissed")
            self.assertEqual(store.detail(a["id"])["project"]["revision"],1)
            with store.db() as db:self.assertEqual(db.execute("SELECT count(*) FROM jobs").fetchone()[0],0)

if __name__=="__main__":unittest.main()
