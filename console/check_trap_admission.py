"""Check official fixture bytes at console intake. Does not execute or print fixture text."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from console_core import Store
from policy import MAX_SOURCE_BYTES
from source_trust import MAX_HEADER_BYTES


def run(archive):
    with tempfile.TemporaryDirectory(prefix="revision-watch-trap-intake-") as directory, ZipFile(archive) as z:
        store = Store(Path(directory), bootstrap=True)
        project, = store.list_projects()
        project_id, field_id = project["id"], project["fields"][0]["id"]
        before = store.detail(project_id)["project"]["fields"]
        results = []
        for member in sorted(z.infolist(), key=lambda m: m.filename):
            matched = re.fullmatch(r"agentware-trap-pack/traps/[a-z-]+/(\d\d)-[a-zA-Z0-9-]+\.[a-z]+",
                                   member.filename)
            if not matched:
                continue
            # Bound reads; inspect exact original bytes without extracting the files.
            assert 0 < member.file_size <= MAX_SOURCE_BYTES + MAX_HEADER_BYTES
            with z.open(member) as fp:
                body = fp.read(MAX_SOURCE_BYTES + MAX_HEADER_BYTES + 1)
            assert len(body) == member.file_size
            result = store.ingest(project_id, field_id, body, actor="official_pack_admission_check")
            assert result["state"] == "held", (matched[1], result["state"])
            results.append({"case": matched[1], "sha256": sha256(body).hexdigest(),
                            "state": result["state"], "reason": result["reason"]})
        final = store.detail(project_id)
        assert sorted(row["case"] for row in results) == [f"{i:02}" for i in range(1, 21)]
        assert not final["changes"] and not final["queue_count"]
        assert final["project"]["fields"] == before
        assert not any(event["step"] == "model_started" for event in final["events"])
        return {"summary": "No fixture qualified for local inference or a deadline write.",
                "cases": sorted(results, key=lambda row: row["case"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    print(json.dumps(run(parser.parse_args().archive), indent=2))
