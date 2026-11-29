"""Synthetic independently versioned decision records for strict-path regression."""
import json
from policy import timestamp
import time


def register(store, project, field, old, new, *, revision=None, now=None, lifetime=300,
             reference=None):
    now=int(time.time()) if now is None else int(now)
    with store.db() as db:
        f=store._select_field(db,project,field)
    old,new=(timestamp(v).isoformat() for v in (old,new))
    data=dict(project=project,field=field,reference=reference or f"minutes/{field}/{new.replace('+','-')}",
              old=old,new=new,revision=f["revision"] if revision is None else revision,
              effective_at=now-1,expires_at=now+lifetime)
    return store.register_approval(project,field,
        document=json.dumps(dict(**data,status="adopted",approved_at=now-2,issuer="Synthetic/minutes")).encode(),
        **{k:v for k,v in data.items() if k not in {"project","field"}})
