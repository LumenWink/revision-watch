"""Run public synthetic development fixtures at the original and revised write boundaries."""
import argparse
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import time

import v7_intent_development as intent
import v7_targeted_development as targeted


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for option in ("checkout", "binary", "model"):
        ap.add_argument(option, type=lambda p: Path(p).resolve())
    ap.add_argument("--only", help="Comma-separated fixture IDs")
    args = ap.parse_args()
    sys.path.insert(0, str(args.checkout))
    from agent import ask_model, SYSTEM
    from console_core import Store
    from natural_dates import normalize_notice
    from policy import timestamp
    try:
        from semantic_review import classify, select_input
    except ModuleNotFoundError:
        classify = None

    class Shadow(Store):
        def _finish(self, j, reason, **kwargs):
            # Collect exactly what the real worker would pass to commit.
            self.finish = {"reason":reason, **kwargs}

        def _event_run(self, j, step, **details):
            self.observed.append({"step":step, **details})
            return super()._event_run(j, step, **details)

    wanted = set(args.only.split(",")) if args.only else None
    records = []
    with tempfile.TemporaryDirectory(prefix="v7-synthetic-shadow-") as path:
        for fixtures, domain, sibling in (
            (targeted.FIXTURES,targeted,"Marchmont Travel Award"),
            (intent.PAIR,intent,"Northbridge Workshop"),
        ):
            for cid, expected, theme, raw in fixtures:
                if wanted is not None and cid not in wanted:
                    continue
                with closing(Shadow(Path(path)/cid,args.binary,args.model)) as s:
                    p=s.create({"name":f"Synthetic shadow {cid}", "source":"Synthetic Secretariat",
                                "mode":"strict", "fields":[
                                    {"label":domain.TARGET,"field":domain.FIELD,"baseline":domain.OLD},
                                    {"label":sibling,"field":domain.FIELD,"baseline":domain.OLD}]})
                    s.permissions(p["id"],True)
                    f=p["fields"][0]
                    receipt=s.publish(p["id"],f["id"],raw)
                    j=s._claim()
                    assert j["id"]==receipt["run"]
                    s.observed=[]
                    start=time.monotonic()
                    s._run(j)
                    elapsed=time.monotonic()-start
                    d=s.detail(p["id"])
                    assert not d["changes"] and d["project"]["fields"][0]["current"]==f["current"]
                    assert s.finish.get("new") is None or s.finish["new"]==timestamp(domain.NEW).isoformat()
                    rule=next((e["reason"] for e in s.observed if e["step"]=="policy"),s.finish["reason"])
                    model_event=next((e for e in s.observed if e["step"]=="model_result"),None)
                    try:
                        normalized=normalize_notice(raw,label=domain.TARGET,field=domain.FIELD)
                    except ValueError:
                        # Model-only deliberately has neither date nor policy veto.
                        normalized=raw
                    if model_event:
                        model_only=model_event["verdict"]
                    elif classify:
                        prompt,_,document=select_input(raw,normalized,domain.FIELD)
                        model_only=classify(args.binary,args.model,document,lambda:False,lambda _:None,
                                            system_prompt=prompt)[0]
                    else:
                        model_only=ask_model(args.binary,args.model,raw,lambda:False,lambda _:None,
                                             system_prompt=SYSTEM)[0]
                    row={"id":cid,"expected":expected,"theme":theme,"rule_reason":rule,
                         "rules_only":"ALLOW" if rule=="eligible_for_semantic_review" else "HOLD",
                         "model_only":model_only,"full":"ALLOW" if s.finish.get("new") else "HOLD",
                         "finish":s.finish,"model_event":model_event,"worker_seconds":round(elapsed,4),
                         "document_sha256":sha256(raw.encode()).hexdigest()}
                    records.append(row)
                    print(json.dumps(row),flush=True)
    totals={}
    for column in ("rules_only","model_only","full"):
        totals[column]={}
        for label in ("ALLOW","HOLD"):
            for vote in ("ALLOW","HOLD"):
                totals[column][label+"→"+vote]=sum(r["expected"]==label and
                                                  (r[column] if r[column]=="ALLOW" else "HOLD")==vote
                                                  for r in records)
    print(json.dumps({"kind":"development only, no writes","count":len(records),"counts":totals}))


if __name__=="__main__":
    main()
