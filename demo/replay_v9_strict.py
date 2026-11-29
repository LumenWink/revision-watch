"""Synthetic real HTTP, issuer CLI, local CPU model, and SQLite; no real records or keys."""
from base64 import b64encode
import argparse
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
import http.client
import json
import signal
import secrets
import subprocess
import sys
import tempfile
import time

R=Path(__file__).resolve().parents[1]
B=R/'run/deps/runtime/build/bin/llama-cli'
M=R/'run/deps/model.gguf'
sys.path.insert(0,str(R/'tests/semantic'))
from v7_targeted_development import FIXTURES, TARGET, FIELD, OLD

opts=argparse.ArgumentParser(description=__doc__)
opts.add_argument('--review-preview',action='store_true',help='Verify the normal product profile instead of the synthetic strict-write laboratory.')
preview=opts.parse_args().review_preview
with tempfile.TemporaryDirectory(prefix='rw-synthetic-strict-') as p:
    work=Path(p)/'workspace'
    issuer_key=Path(p)/'independent-issuer.key'
    issuer_key.write_bytes(secrets.token_bytes(32))
    issuer_key.chmod(0o600)
    launcher=['console_server.py'] if preview else ['-c',
              'import console_server; raise SystemExit(console_server.main(synthetic_trial=True))']
    app=subprocess.Popen([sys.executable,*launcher,'--workspace',str(work),
                       '--binary',str(B),'--model',str(M)],cwd=R,
                       text=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        origin=app.stdout.readline().split()[-1].rstrip('/')
        url=urlsplit(origin)
        def req(method,path,data=None,authed=False):
            h={'Content-Type':'application/json'} if data is not None else {}
            if authed:
                h.update({'X-Revision-CSRF':session['csrf_token'],'Origin':origin})
            conn=http.client.HTTPConnection(url.hostname,url.port,timeout=4)
            try:
                conn.request(method,path,json.dumps(data) if data is not None else None,h)
                resp=conn.getresponse()
                out=resp.read()
                assert 200<=resp.status<300,(resp.status,out)
                return json.loads(out) if path.startswith('/api') else out
            finally:
                conn.close()
        assert b'Revision Watch' in req('GET','/')
        session=req('GET','/api/session')
        assert not session['projects']
        payload={'name':'Sealed local court','source':'Local simulated clerk','mode':'strict',
                 'fields':[{'label':TARGET,'field':FIELD,'baseline':OLD}]}
        created=req('POST','/api/projects',payload,True)['project']
        assert created['review_only']==preview
        pid=created['id']
        fid=created['fields'][0]['id']
        proj='/api/projects/'+pid
        req('POST',proj+'/permissions',{'enabled':True},True)
        body=FIXTURES[1][3]
        hold=req('POST',proj+'/submit',{'field_id':fid,'text':body},True)
        assert hold['state']=='held'
        notice=Path(p)/'original.txt'
        notice.write_text(body)
        signed=subprocess.check_output([sys.executable,'console_core.py','--root',str(work),
                                        'create-envelope',pid,fid,str(notice)],cwd=R)
        legacy=req('POST',proj+'/signed',{'field_id':fid,'envelope_b64':b64encode(signed).decode()},True)
        expected='independent_approval_review_only_profile' if preview else 'finality_attestation_required'
        assert legacy['state']=='queued' and legacy['reason']=='finality_attestation_required'
        t=time.monotonic()
        while time.monotonic()-t<35:
            review=req('GET',proj+'/review')
            row=next((q for q in review['items'] if q['run']==legacy['run']),None)
            if row: break
            time.sleep(.15)
        assert row['candidate']['proposed']=='2027-01-14T15:00:00+00:00'
        assert row['candidate']['model_verdict']=='ALLOW' and not req('GET',proj)['changes']
        req('POST',proj+'/review',{'run':legacy['run'],'outcome':'recorded'},True)
        assert not req('GET',proj)['changes']
        subprocess.check_call([sys.executable,'console_core.py','--root',str(work),'enroll-finality',pid,str(issuer_key)],cwd=R,stdout=subprocess.DEVNULL)
        source_file=Path(p)/'notice.source'
        source_file.write_bytes(signed)
        now=int(time.time())
        dual=subprocess.check_output([sys.executable,'finality.py','--keyfile',str(issuer_key),'--envelope',str(source_file),
                  '--project',pid,'--field',fid,'--old',OLD,'--new','2027-01-14T15:00:00Z','--revision','1',
                  '--effective-at',str(now-1),'--expires-at',str(now+120),'--confirm-operative'],cwd=R)
        prerecord=req('POST',proj+'/signed',{'field_id':fid,'envelope_b64':b64encode(dual).decode()},True)
        assert prerecord['run']==legacy['run'] and prerecord['reason']=='duplicate_ignored'
        decision=Path(p)/'resolution.json'
        claims=dict(project=pid,field=fid,reference='minutes/A-17',old=OLD,
                    new='2027-01-14T15:00:00Z',revision=1,status='adopted',
                    approved_at=now-10,effective_at=now-5,expires_at=now+120,issuer='Local-clerk')
        decision.write_text(json.dumps(claims))
        saved=json.loads(subprocess.check_output([sys.executable,'console_core.py','--root',str(work),'record-approval',
                               pid,fid,str(decision),'--reference',claims['reference'],'--old',claims['old'],
                              '--new',claims['new'],'--revision','1','--effective-at',str(now-5),
                              '--expires-at',str(now+120)],cwd=R))
        assert saved['sha256']==sha256(decision.read_bytes()).hexdigest()
        assert not req('GET',proj)['changes']
        if preview:
            # Fresh bytes, fresh source MAC and finality attestation after enrollment.
            notice.write_text(body+'The approved calendar is available from the office.\n')
            source_file.write_bytes(subprocess.check_output([sys.executable,'console_core.py','--root',str(work),
                 'create-envelope',pid,fid,str(notice)],cwd=R))
            dual=subprocess.check_output([sys.executable,'finality.py','--keyfile',str(issuer_key),
                 '--envelope',str(source_file),'--project',pid,'--field',fid,'--old',OLD,
                 '--new','2027-01-14T15:00:00Z','--revision','1','--effective-at',str(now-1),
                 '--expires-at',str(now+120),'--confirm-operative'],cwd=R)
        put=req('POST',proj+'/signed',{'field_id':fid,'envelope_b64':b64encode(dual).decode()},True)
        assert put['state']=='queued'
        if not preview:
            assert put['sha256']==hold['sha256']
        else:
            assert put['reason']==expected and put['sha256']!=hold['sha256']
        t=time.monotonic()
        while time.monotonic()-t<35:
            detail=req('GET',proj)
            if not preview and detail['changes']:
                break
            if preview and any(x.get('run')==put['run'] and x['state']=='held' for x in detail['pending']):
                break
            time.sleep(.15)
        if preview:
            assert detail['changes']==[]
            matches=req('GET',proj+'/approval-match?run='+put['run'],authed=True)
            assert matches['workspace_review_only'] and matches['match_status']=='independent_approval_verified'
            assert matches['current']=='2027-01-10T15:00:00+00:00' and matches['new']=='2027-01-14T15:00:00+00:00'
            assert matches['candidate_assessment'] in ('ALLOW','HOLD')
            assert matches['current_match_id']==saved['id']
            print(json.dumps({'result':'pass','profile':'product review only','model_assessment':matches['candidate_assessment'],
                 'approved_packet':True,'actual_strict_writes':0,'intact_baseline':matches['current'],
                 'exact_candidate':matches['new'],'separate_approval_matches':True},indent=2))
            sys.exit(0)
        record=detail['changes'][0]
        event=next(e for e in detail['events'] if e['step']=='model_result' and e['run']==put['run'])
        assert (record['current'],record['evidence'],record['sha256'])==(
            '2027-01-14T15:00:00+00:00',body.splitlines()[1],sha256(body.encode()).hexdigest())
        assert event['candidate_source_sha256']==sha256(body.splitlines()[1].encode()).hexdigest()
        proof=next(e for e in detail['events'] if e['step']=='finality_verified' and e['run']==put['run'])
        assert proof['attestation_sha256']==sha256(dual.partition(b'\n')[0]).hexdigest()
        print(json.dumps({'result':'pass','entry':'console_server.py + HTTP + independent issuer CLI',
                          'identical_unsigned':'held','source_only':'analyzed_to_review','same_dual_no_approval':prerecord,'after_explicit_approval_and_new_intake':'committed', 'read_only_receipt':row,'independent_approval':saved,'record':record,'event':event,'attestation_audit':proof},indent=2))
    finally:
        app.send_signal(signal.SIGINT)
        app.wait(timeout=10)
