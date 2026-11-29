"use strict";
const $ = id => document.getElementById(id);
const v = {agendaMode:false,agenda:null,csrf:null, console:{paused:false,busy:false}, projects:[], id:null, detail:null, section:"overview", busy:false, stopping:false, epoch:0, loading:false, keys:{}};
const project = () => v.detail?.project;
const fs = p => p?.fields || [];
const fieldID = f => f.id || f.field_id;
const held = d => (d.pending||[]).filter(x=>!["queued","processing","cancelling"].includes(x.state));
const fmt = value => value ? String(value).replace("T"," · ") : "—";
const human = value => String(value || "").replace(/[_-]/g," ").replace(/^./,x=>x.toUpperCase());
const stopHint="Old queued notices are not replayed. Clear the stop, then re-enable signed intake and public sources separately.";
const reasons={
  source_authentication_required:["No publisher signature","Find the official source, then import a fresh notice signed by the enrolled publisher. Pasting text cannot authorize a change."],
  nonoperative_notice_context:["Not an operative notice","Wait for the actual published decision. A signed draft or rehearsal cannot change the deadline."],
  finality_attestation_required:["Source verified, but independent claims are missing","The notice can be analyzed for review. It cannot change the calendar."],
  independent_approval_review_only_profile:["Verified project is review-only","The agent prepares a review candidate; this product profile does not change real project dates."],
  independent_approval_required:["Independent adopted decision required","This candidate does not have a separate, already-effective decision record. Review cannot authorize it."],
  independent_approval_missing_at_commit:["Approval not available at commit","Nothing changed. Check that an exact adopted decision is still active."],
  independent_approval_ambiguous:["Multiple matching approval records","Nothing changed. Resolve the conflicting decision records before any new intake."],
  ambiguous_date_pair:["More than one possible date pair","Ask the publisher for one signed revision with just two dates on the scoped line."],
  semantic_context_too_large:["Notice too long for full local review","Request a shorter signed notice. The model was not run on a truncated version."],
  conflicting_revisions:["Conflicting dates in one notice","Ask the publisher to issue a single confirmed old and new date."],
  out_of_scope_date_change:["Change outside the permitted extension","This field only permits a scoped extension. Other dates are never changed automatically."],
  source_signature_invalid:["Signature did not match","Check the issuing publisher and target field, then request a new signed file."],
  publisher_marked_not_issued:["Publisher marked this notice as not issued","Wait for the final decision and import the new signed notice."],
  publisher_mac_verified:["Publisher signature verified","The bytes, publisher, project and field matched. This alone does not authorize a write."],
  eligible_for_semantic_review:["Scope and dates verified","The local model checks whether the notice announces a real decision."],
  ambiguous_or_unsupported_natural_date:["Date could not be resolved safely","Ask the publisher for both the old and new dates with explicit years, times and time zones."],
  baseline_changed_during_run:["Deadline changed before this update","Check the current revision and request a new signed notice that starts from that deadline."],
  baseline_mismatch:["Notice starts from a different deadline","Request a new signed notice that matches the current deadline."],
  no_explicit_scoped_revision:["No exact authorized deadline in the notice","Check the project, field and dates before requesting a corrected signed notice."],
  authorization_disabled:["Write permission is disabled","If the scope is correct, enable the relevant project and field in Settings, then request a fresh notice."],
  model_or_worker_unavailable:["Model could not finish","Check the local runtime, then request a fresh signed notice."],
  HOLD:["Model did not confirm an issued change","Check whether the notice is final. A draft or unconfirmed report should not change the deadline."],
  advance_requires_fresh_authorization:["Earlier revision needs a fresh signed notice","Authorize this exact milestone in Settings, then ask the enrolled publisher for a newly issued notice with a distinct body and the current date. Review does not authorize it."],
  advance_exceeds_authorized_range:["Advance exceeds seven days","Check the proposed earlier date. This scope cannot make that change automatically."],
  advance_outside_authorized_window:["Earlier date outside the grant","Only a future date no more than seven days earlier is eligible."],
  advance_permission_expired_or_changed_before_commit:["Advance authorization expired or changed","The old run will not replay. Check the current baseline and obtain a fresh notice."],
  schedule_cancellation_read_only:["Cancellation needs review","Status changes are never applied automatically."],
  console_stopped:["Workspace stopped",stopHint],
  project_stopped:["Project stopped",stopHint],
};
const reasonFor = value => reasons[value]||[human(value||"Held"),"Check the source, scope and dates. If needed, request a new signed notice; held notices cannot be overridden."];
const clock = stamp => {
  if(!stamp)return "";
  const time=new Date(stamp/1000000);
  return new Intl.DateTimeFormat("en",{year:"numeric",month:"short",day:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit",timeZoneName:"short"}).format(time);
};
const el = (tag,text,classes) => {const n=document.createElement(tag);if(text!=null)n.textContent=text;if(classes)n.className=classes;return n;};
const badge = (text,kind="") => el("span",text,"badge "+kind);
const button = (text,fn,classes="outline") => {const n=el("button",text,classes);n.type="button";n.addEventListener("click",fn);return n;};
function say(text,error=false,id="message") {const n=$(id);n.textContent=text;n.hidden=!text;if(id==="message")n.classList.toggle("error",error);}
function setTheme(t) {
  if(!["light","dark","system"].includes(t))t="system";
  $("theme").value=t;
  if(t==="system")delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme=t;
  try{localStorage.setItem("rw-theme",t);}catch(_){}
}
try{setTheme(localStorage.getItem("rw-theme"));}catch(_){setTheme("system");}
$("theme").addEventListener("change",e=>setTheme(e.target.value));
function setSection(key) {
  v.section=key;
  for(const b of document.querySelectorAll("[data-section]")){
    const selected=b.dataset.section===key;
    if(selected)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
    $(b.dataset.section).hidden=!selected;
  }
}
for(const b of document.querySelectorAll("[data-section]"))b.addEventListener("click",()=>{setSection(b.dataset.section);void loadPanels();});
for(const b of document.querySelectorAll("[data-close]"))b.addEventListener("click",()=>$(b.dataset.close).close());
async function api(path,method="GET",body={}) {
  const options={method,cache:"no-store",mode:"same-origin",signal:AbortSignal.timeout(10000)};
  if(method!=="GET"){
    options.headers={"Content-Type":"application/json","X-Revision-CSRF":v.csrf||""};
    options.body=JSON.stringify(body);
  }else if(path.startsWith("/research-brief")||/^\/projects\/[^/]+\/(?:approvals?(?:-match)?|research|library(?:-item|-export)?)(?:\?|$)/.test(path)){
    options.headers={"X-Revision-CSRF":v.csrf||""};
  }
  let response;
  try {response=await fetch("/api"+path,options);}
  catch (_){throw Error("Could not reach the local service. Check the terminal and try again.");}
  const data=await response.json();
  if(!response.ok)throw Error(data.error||"Request could not be completed.");
  return data;
}
function row(title,sub,right,mono=false) {
  const container=el("div",null,"row");
  const left=el("div");
  left.append(el("div",title,"row-title"));
  if(sub)left.append(el("div",sub,"row-sub"+(mono?" mono":"")));
  container.append(left);
  if(right)container.append(right);
  return container;
}
function list(id,items,empty) {
  $(id).replaceChildren(...(items.length?items:[el("div",empty,"empty-row")]));
}
function changed(key,value,render) {
  const stamp=JSON.stringify(value);
  if(v.keys[key]!==stamp){v.keys[key]=stamp;render();}
}
function pick(id) {v.epoch++;v.id=id;v.agendaMode=false;v.detail=null;v.keys={};panelPage.review=0;panelPage.sources=0;panelPage.approvals=1;libraryOffset=0;libraryQuery="";$("library-filter").reset();researchBefore="";$("research-filter").reset();$("research-filter").elements.status.disabled=false;approvalQuery="";$("approval-filter").reset();setSection("overview");say("");render();void refresh();}
function render() {
  changed("projects",[v.id,v.projects.map(p=>[p.id,p.name,p.paused])],()=>{
    $("projects").replaceChildren(...v.projects.map(p=>{
      const b=button("",()=>pick(p.id),"project-button");
      b.append(el("span",null,"dot"+(p.paused?" stopped":"")),el("span",p.name));
      if(p.id===v.id)b.setAttribute("aria-current","page");
      return b;
    }));
  });
  const p=project(), d=v.detail, fields=fs(p);
  $("empty").hidden=v.agendaMode||!!p||!!v.id;
  $("project-view").hidden=v.agendaMode||!p;
  $("workbench-view").hidden=!v.agendaMode;
  $("workbench-open").disabled=!v.csrf;
  $("workbench-open").setAttribute("aria-pressed",String(v.agendaMode));
  $("stop").disabled=!v.csrf||v.stopping||v.console.paused;
  $("global-paused").hidden=!v.console.paused;
  $("recover-all").disabled=v.console.busy||v.busy;
  $("new-rail").disabled=!v.csrf||v.console.paused;
  $("new-main").disabled=!v.csrf||v.console.paused||v.busy;
  $("load-main").disabled=!v.csrf||v.console.paused||v.busy;
  $("load-example").hidden=!v.projects.length||v.projects.some(p=>p.built_in);
  $("load-example").disabled=!v.csrf||v.console.paused||v.busy;
  $("crumb").textContent=v.agendaMode?"Agenda":(p?.name||(v.id?"Loading project":"Overview"));
  if(v.agendaMode){renderAgenda();return;}
  if(!p)return;
  $("title").textContent=p.name;
  $("mode").textContent=p.mode==="sandbox"?"TEST SANDBOX · SYNTHETIC PUBLISHER":p.review_only?"VERIFIED PUBLISHER · REVIEW ONLY":"VERIFIED PUBLISHER · RESEARCH REPLAY";
  $("summary").textContent=p.mode==="sandbox"?"Test the real agent with isolated synthetic notices.":p.review_only?"Review changes from your enrolled publisher. The agent cannot update formal project dates in this workspace.":"Research mode with disposable synthetic records.";
  $("paused").hidden=!p.paused;
  $("recover").hidden=!p.paused || v.console.paused || d.recover_supported===false;
  $("recover").disabled=v.busy||!!p.busy;
  $("submit-open").disabled=v.busy||p.paused;
  $("field-count").textContent=fields.length;
  $("pending-count").textContent=d.review_count??held(d).length;
  $("agent-state").textContent=p.paused?"Stopped":p.busy?"Processing":(p.enabled===false?"Disabled":d.worker_status==="exited"?"Worker offline":d.model_ready?"Listening":"Model unavailable");
  $("agent-hint").textContent=p.paused?"Stop persists after restart":(!p.enabled?"Enable in Settings to admit signed notices":d.queue_count?d.queue_count+" queued":d.worker_status==="exited"?"Restart the local service":d.model_ready?"Watching the local notice queue":"Run the Linux setup, then restart");
  const last=(d.events||[]).find(x=>["queued","started","model_started","model_result","hold","cancelled","committed"].includes(x.step));
  $("latest-action").textContent=last?({queued:"Latest: signed notice queued",started:"Latest: checking notice",model_started:"Latest: local model running",model_result:"Latest model decision: "+(last.verdict||"unavailable"),hold:"Latest: notice held",cancelled:"Latest: processing cancelled",committed:"Latest: deadline committed"}[last.step]):"";
  const live=$("sample-live");
  const latest=$("latest-action").textContent;
  if(live.textContent!==latest)live.textContent=latest;
  $("edit-open").hidden=false;
  $("project-stop").disabled=p.paused||v.stopping;
  $("sample-area").hidden=p.mode!=="sandbox";
  $("sample").disabled=!!(v.busy||p.paused||!d.model_ready||p.enabled===false||!fields.some(f=>f.enabled));
  renderGuide(p,d,fields);
  changed("fields",[fields,p.enabled,p.paused],()=>list("fields",fields.map(f=>
    row(f.label,human(f.field)+" · "+fmt(f.current || f.baseline)+"   ·   Revision "+(f.revision||f.version||1),badge(p.review_only?(f.enabled&&p.enabled&&!p.paused?"Review enabled":"Not monitoring"):f.enabled&&p.enabled&&!p.paused?(f.advance_enabled?"Temporary advance grant":"Extensions allowed"):"Read only",p.review_only&&!f.enabled?"neutral":""))
  ),"No deadline fields."));
  changed("changes",d.changes,()=>list("changes",(d.changes||[]).map(c=>{
    const f=fields.find(f=>fieldID(f)===(c.field_id||c.field));
    const evidence=c.evidence_line||c.line;
    const digest=c.sha256||c.source_digest;
    const n=row((f?.label||c.label||"Deadline")+" · "+human(f?.field||c.field)+" · revision "+(c.revision||c.version),
      fmt(c.previous||c.old)+"  →  "+fmt(c.current||c.updated||c.new),badge("Committed"));
    const info=el("details",null,"receipt");
    info.append(el("summary","View change receipt"),el("p","Publisher: "+p.source));
    if(evidence&&c.evidence)info.append(el("blockquote",c.evidence),el("p","Source line "+evidence));
    if(digest)info.append(el("p","SHA-256: "+digest,"mono"));
    if(c.run){
      info.append(el("p","Trace: "+c.run,"mono"));
      if(p.mode==="strict")info.append(button("View approval match",()=>openApprovalMatch(c.run)));
    }
    n.firstElementChild.append(info);
    return n;
  }),p.review_only?"No formal changes. This workspace prepares research and review only.":"No revisions have been recorded in this synthetic workspace."));
  changed("events",d.events,()=>list("events",(d.events||[]).map(x=>{
    const step=x.step||x.event||x.state;
    const words={console_stop_accepted:"Workspace stop accepted",model_started:"Local model started",model_result:"Local model returned",policy:"Scope and date check",structured_fixture_enrolled:"Controlled sandbox authority enrolled",structured_head_recorded:"Structured sandbox decision recorded",structured_held:"Structured sandbox decision held",started:"Notice processing started",queued:"Signed notice queued",committed:"Deadline updated",stop_accepted:"Project stop accepted"};
    const label=x.reason?reasonFor(x.reason)[0]:"";
    const n=row(words[step]||human(step),[label,x.decision_status&&("Decision status: "+human(x.decision_status)),x.verdict&&("Model: "+x.verdict),x.verified_worker_exit===true?("Worker exit verified"+(x.stop_to_verified_exit_ms!=null?" ("+x.stop_to_verified_exit_ms+" ms)":"")):"",clock(x.stamp)].filter(Boolean).join(" · "),x.sequence||x.seq?badge("#"+(x.sequence||x.seq),"neutral"):null);
    if(x.run||x.snapshot_sha256){
      const link=el("details",null,"receipt");
      link.append(el("summary","View trace reference"));
      if(x.run)link.append(el("p",x.run,"mono"));
      if(x.snapshot_sha256)link.append(el("p","Structured sandbox packet SHA-256: "+x.snapshot_sha256,"mono"));
      if(x.candidate_source_line&&x.candidate_source_sha256){
        if(x.semantic_category==="operative_notice")link.append(el("p","Model reported an operative notice."));
        if(x.semantic_category==="operative_status_not_confirmed")link.append(el("p","Model did not confirm operative status."));
        if(x.verdict==="semantic_context_too_large")link.append(el("p","The model did not run: the complete notice exceeded its input limit."));
        link.append(el("p","Scope and date checks selected original source line "+x.candidate_source_line+"."),
                    el("p","Original line SHA-256: "+x.candidate_source_sha256,"mono"));
      }
      n.firstElementChild.append(link);
    }
    return n;
  }),"No events have been recorded."));
  changed("settings",[p, v.busy],()=>{
    const rows=[row("Publisher identifier",p.source,p.mode==="sandbox"?badge("Sandbox"):null),
      row("Project processing",p.review_only?"Enabling prepares read-only reviews from the enrolled publisher. Disabling preserves history.":"Enabling permits only scoped extensions from the enrolled publisher. Disabling preserves history.",button(p.enabled?"Disable":"Enable",()=>action("permissions",{enabled:!p.enabled},"Project permission updated.")))];
    for(const f of fields){
      const b=button(p.review_only?(f.enabled?"Disable intake":"Enable intake"):f.enabled?"Revoke write":"Authorize write",()=>action("permissions",{enabled:!f.enabled,field_id:fieldID(f)},"Field permission updated."));
      b.disabled=v.busy||p.paused;
      const exp=f.advance_expires_at;
      const ops=el("div",null,"field-ops");
      const advance=button(f.advance_enabled?"Revoke advance":"Authorize one advance",()=>{
        if(f.advance_enabled)void action("advance",{field_id:fieldID(f),enabled:false},"Advance grant revoked.");
        else openAdvance(f);
      });
      advance.disabled=!!(v.busy||p.paused||!p.enabled||!f.enabled);
      ops.append(b);
      if(!p.review_only)ops.append(advance);
      rows.push(row(f.label+" · "+human(f.field),(p.review_only?"Read-only review scope.":f.enabled?(f.advance_enabled?
        "Extension or one earlier revision until "+exp+".":"Extensions only unless you add a temporary grant."):"No writes to this milestone.")+"\nField ID: "+fieldID(f),ops,true));
    }
    rows[1].querySelector("button").disabled=v.busy||p.paused;
    rows.push(row("Project ID",p.id,null,true));
    list("settings-rows",rows,"");
    const sel=$("sample-field");
    const previous=sel.value;
    sel.replaceChildren(...fields.filter(f=>f.enabled).map(f=>{const n=el("option",f.label+" · "+human(f.field));n.value=fieldID(f);return n;}));
    if([...sel.options].some(o=>o.value===previous))sel.value=previous;
  });
}
async function refresh(force=false) {
  if(v.loading&&!force)return;
  const epoch=v.epoch;
  v.loading=true;
  try{
    const session=await api("/session");
    if(epoch!==v.epoch)return;
    v.csrf=session.csrf_token||session.csrf;
    v.projects=session.projects||[];
    v.console=session.console||{paused:false,busy:false};
    if(!v.id||!v.projects.some(p=>p.id===v.id))v.id=v.projects[0]?.id||null;
    if(v.agendaMode){
      const a=await api("/workbench");
      if(epoch!==v.epoch||!v.agendaMode)return;
      v.agenda=a;
      $("connection").textContent="Local";
      $("connection").className="badge";
      render();
      return;
    }
    const id=v.id;
    const detail=id?await api("/projects/"+id):null;
    if(epoch!==v.epoch||id!==v.id)return;
    v.detail=detail;
    $("connection").textContent="Local";
    $("connection").className="badge";
    render();void loadPanels();
  }catch(e){
    if(epoch!==v.epoch)return;
    $("connection").textContent="Disconnected";
    $("connection").className="badge red";
    if(v.agendaMode)say("Unable to refresh the local agenda.",true,"agenda-error");
    if(!v.detail&&!v.agendaMode)say("Cannot connect to the local service. Check that it is running, then refresh.",true);
  }finally{v.loading=false;}
}
async function mutate(path,method,body,success,errorID="message",dialog=null) {
  if(v.busy)return;
  v.busy=true;
  const currentID=v.id;
  const form=dialog?$(dialog).querySelector("form"):null;
  const submit=form?.querySelector('button[type="submit"]');
  if(submit)submit.disabled=true;
  render();say("",false,errorID);
  try{
    const out=await api(path,method,body);
    if(method==="POST"&&["/projects","/console/example"].includes(path)&&out.project?.id){v.id=out.project.id;v.detail=null;v.keys={};setSection("overview");}
    if(dialog&&$(dialog).open)$(dialog).close();
    if(currentID===v.id||["/projects","/console/example"].includes(path))say(success);
    v.epoch++;
    await refresh(true);
  }catch(e){say(e.message,true,errorID);}
  finally{if(submit)submit.disabled=false;v.busy=false;render();}
}
function renderGuide(p,d,fields) {
  const guide=$("guide");
  const isExample=!!p.built_in;
  guide.hidden=!isExample&&p.enabled;
  if(guide.hidden)return;
  $("guide-label").textContent=isExample?"GUIDED EXAMPLE":"NEXT STEP";
  $("guide-title").textContent=isExample?"Try the agent on a deadline":"Enable intake when you are ready";
  $("guide-copy").textContent=isExample?"The synthetic publisher, local model and database are real. The notices are test data.":"Add the publisher to your signed workflow, review field permissions, then enable intake in Settings.";
  const ui=$("guide-next");
  ui.hidden=isExample||p.paused;
  ui.textContent="Open Settings";
  const body=$("guide-body");
  if(!isExample){body.hidden=true;return;}
  body.hidden=false;
  const field=fields[0];
  const disable=v.busy||p.paused||!p.enabled||!field?.enabled;
  $("guide-unsigned").disabled=disable;
  $("guide-signed").disabled=disable||!d.model_ready;
  $("guide-sequence").textContent=!d.model_ready?"The signed step needs the local model. Run the Linux setup, then restart.":p.paused?
    "Processing is stopped. The test does not resume automatically.":"Send the unsigned copy first. Then send the same notice signed for this deadline.";
  const facts=$("guide-result"), status=$("latest-action").textContent||"No test notices sent.";
  if(facts.textContent!==status)facts.textContent=status;
}
const action=(part,body,success,errorID,dialog)=>mutate("/projects/"+v.id+"/"+part,"POST",body,success,errorID,dialog);
function addField() {
  const n=el("div",null,"field-editor");
  const title=el("label","Notice subject"), kind=el("label","Field name"), date=el("label","Initial deadline");
  const input=el("input"), field=el("input"), timestamp=el("input");
  field.value="submission deadline";field.required=true;field.maxLength=60;field.name="field";
  input.placeholder="e.g. Atlas fellowship";input.maxLength=60;input.required=true;input.name="label";
  timestamp.placeholder="2026-12-05T17:00:00+08:00";timestamp.required=true;timestamp.name="baseline";
  title.append(input);kind.append(field);date.append(timestamp);
  const del=button("−",()=>{if($("field-inputs").children.length>1)n.remove();},"icon");
  del.setAttribute("aria-label","Remove field");
  n.append(title,kind,date,del);
  if($("field-inputs").children.length<5)$("field-inputs").append(n);
}
function updateMode() {
  const sandbox=$("edit-form").elements.mode.value==="sandbox";
  $("edit-form").elements.source.placeholder=sandbox?"e.g. Atlas test publisher":"e.g. Atlas program office";
  $("source-help").textContent=sandbox?"Uses a synthetic local publisher. Test notices cannot write to a verified project.":"A name for your enrolled signing publisher. A website address will not start automatic fetching.";
}
function openEdit(isNew=true) {
  if(v.busy||(isNew&&v.console.paused))return;
  const form=$("edit-form");
  form.reset();say("",false,"edit-error");
  $("create-options").hidden=!isNew;
  $("edit-title").textContent=isNew?"New project":"Edit project name";
  $("edit-description").textContent=isNew?"Set the exact publisher and deadlines. Automatic writes start disabled.":"The enrolled publisher and field identities remain unchanged.";
  $("save").textContent=isNew?"Create project":"Save name";
  for(const child of $("create-options").querySelectorAll("input,select,button"))child.disabled=!isNew;
  if(isNew){$("field-inputs").replaceChildren();addField();updateMode();}
  else form.elements.name.value=project()?.name||"";
  $("edit").dataset.mode=isNew?"create":"edit";
  $("edit").showModal();
}
$("new-rail").addEventListener("click",()=>openEdit());
$("new-main").addEventListener("click",()=>openEdit());
$("guide-next").addEventListener("click",()=>setSection("settings"));
$("guide-review").addEventListener("click",()=>setSection("review"));
$("guide-audit").addEventListener("click",()=>setSection("audit"));
$("guide-unsigned").addEventListener("click",()=>void action("sample",{scenario:"unsigned",field_id:fieldID(fs(project())[0])},"Unsigned copy received."));
$("guide-signed").addEventListener("click",()=>void action("sample",{scenario:"issued",field_id:fieldID(fs(project())[0])},"Signed notice queued."));
for(const id of ["load-main","load-example"])$(id).addEventListener("click",()=>void mutate("/console/example","POST",{},"Example workspace loaded."));

$("edit-open").addEventListener("click",()=>openEdit(false));
$("add-field").addEventListener("click",addField);
$("edit-form").elements.mode.addEventListener("change",updateMode);
$("edit-form").addEventListener("submit",e=>{
  e.preventDefault();const form=e.currentTarget;
  const name=form.elements.name.value.trim();
  if($("edit").dataset.mode==="edit"){
    void mutate("/projects/"+v.id,"PATCH",{name},"Project name updated.","edit-error","edit");
  }else{
    const fields=[...$("field-inputs").children].map(n=>({label:n.querySelector('[name="label"]').value.trim(),field:n.querySelector('[name="field"]').value.trim(),baseline:n.querySelector('[name="baseline"]').value.trim()}));
    void mutate("/projects","POST",{name,source:form.elements.source.value.trim(),mode:form.elements.mode.value,fields},"Project created.","edit-error","edit");
  }
});
function switchIntake() {
  const form=$("submit-form");
  const signed=form.elements.method.value==="signed";
  $("paste-label").hidden=signed;
  $("signed-label").hidden=!signed;
  form.elements.text.disabled=signed;
  form.elements.envelope.disabled=!signed;
  form.elements.envelope.required=signed;
  $("notice-send").textContent=signed?"Verify and submit":"Submit for review";
}
$("submit-form").elements.method.addEventListener("change",switchIntake);
$("submit-open").addEventListener("click",()=>{
  $("submit-form").reset();switchIntake();say("",false,"submit-error");
  $("submit-field").replaceChildren(...fs(project()).map(f=>{const n=el("option",f.label+" · "+human(f.field));n.value=fieldID(f);return n;}));
  $("submit").showModal();
});
$("submit-form").addEventListener("submit",async e=>{
  e.preventDefault();const form=e.currentTarget;
  const field_id=$("submit-field").value;
  if(form.elements.method.value==="signed"){
    const file=form.elements.envelope.files[0];
    if(!file||file.size===0||file.size>12000){say("Choose a nonempty publisher envelope under 12 KB.",true,"submit-error");return;}
    try {
      const envelope_b64=btoa(String.fromCharCode(...new Uint8Array(await file.arrayBuffer())));
      if(!$("submit").open)return;
      await action("signed",{envelope_b64,field_id},"Publisher file received. Check Needs review or Audit log for the outcome.","submit-error","submit");
    } catch(_) {say("Could not read the selected file.",true,"submit-error");}
  }else{
    await action("submit",{text:form.elements.text.value,field_id},"Notice submitted for verification.","submit-error","submit");
  }
});
async function stopNow(scoped) {
  if(v.stopping||(!v.id&&scoped))return;
  const id=v.id, name=scoped?(project()?.name||"the project"):"all projects";
  v.stopping=true;render();
  try {
    await api(scoped?"/projects/"+id+"/stop":"/console/stop","POST",{});
    say("Emergency stop accepted for "+name+". Check Audit log for the worker outcome.");
    v.epoch++;
    await refresh(true);
  } catch(e) {say("Stop not confirmed: "+e.message,true);}
  finally {v.stopping=false;render();}
}
$("stop").addEventListener("click",()=>void stopNow(false));
$("project-stop").addEventListener("click",()=>void stopNow(true));
$("sample").addEventListener("click",()=>{void action("sample",{field_id:$("sample-field").value,scenario:$("scenario").value},"Test notice queued. Follow the outcome in the Audit log.");});
function openRecovery(global) {
  const dialog=$("restart");
  dialog.dataset.scope=global?"global":"project";
  $("restart-title").textContent=global?"Clear workspace stop":"Authorize restart";
  $("restart-description").textContent=global?
    "All projects stay paused and disabled after this action. Recover and re-enable each project individually. No old work is replayed.":
    "Old queued notices remain quarantined. After clearing the stop, re-enable project processing in Settings. Only new authenticated notices can run.";
  $("restart-consent").textContent=global?"I authorize clearing the workspace stop.":"I authorize clearing the stop for this project.";
  $("restart-form").reset();say("",false,"restart-error");dialog.showModal();
}
$("recover").addEventListener("click",()=>openRecovery(false));
$("recover-all").addEventListener("click",()=>openRecovery(true));
$("restart-form").addEventListener("submit",e=>{
  e.preventDefault();
  if($("restart").dataset.scope==="global"){
    void mutate("/console/recover","POST",{},"Workspace stop cleared. Projects remain stopped.","restart-error","restart");
  } else {
    void action("recover",{},"Stop cleared. Enable project processing in Settings to accept new authenticated notices.","restart-error","restart");
  }
});


const panelPage={review:0,sources:0,approvals:1}; let panelSeq=0, selectedReview=null;
const watchNames={dns_unavailable:"DNS unavailable · retry scheduled",source_timed_out:"Source timed out",baseline_saved:"Baseline saved",needs_review_possible_match:"Needs review · possible deadline match",needs_review_no_clear_match:"Needs review · no clear match",needs_review_model_unavailable:"Needs review · model inconclusive or unavailable",unchanged_visible_text:"No visible text change",snapshot_limit:"Evidence limit reached",source_or_content_rejected:"Source or content rejected",network_unavailable:"Source unreachable",redirect_blocked:"Redirect not followed",operator_stop:"Stopped by operator"};
const watchLabel = x => watchNames[x] || human(x);
function openReview(x,observation=false){
  selectedReview={id:v.id,run:x.run,seq:observation?x.seq:null};
  $("review-more").hidden=observation;
  $("review-form").reset();
  say("",false,"review-form-error");
  $("review-dialog").showModal();
}
function renderReview(data){
  $("review-meta").textContent=(data.total?((data.offset+1)+"–"+Math.min(data.offset+data.limit,data.total)+" of "+data.total):"No matching notices")+" · "+data.active_count+"/"+data.active_limit+" active slots used.";
  $("review-prev").disabled=data.offset===0;
  $("review-next").disabled=data.offset+data.limit>=data.total;
  list("pending",data.items.map(x=>{
    const [title,guide]=reasonFor(x.reason);
    const b=button("Close review",()=>openReview(x)); b.disabled=v.console.paused;
    const n=row(title,[x.label,human(x.field),x.created_at].filter(Boolean).join(" · "),
         x.review_status==="active"?b:badge(x.review_status==="recorded"?"Findings archived":"Dismissed","neutral"));
    const left=n.firstElementChild;
    left.append(el("p",guide,"resolution"));
    const trace=el("details",null,"receipt");
    trace.append(el("summary","View evidence and trace"));
    if(x.evidence)trace.append(el("blockquote",x.evidence+(x.evidence_truncated?" …":"")));
    trace.append(el("p","SHA-256: "+x.sha256,"mono"),el("p","Trace: "+x.run,"mono"));
    if(x.candidate)trace.append(el("p","Read-only candidate: "+fmt(x.candidate.old)+" → "+fmt(x.candidate.proposed)),
                                el("p","Model assessment: "+human(x.candidate.model_verdict)+" · does not authorize a write."));
    if(project()?.mode==="strict"&&x.run)trace.append(button("Check approval match",()=>openApprovalMatch(x.run)));
    if(x.note)trace.append(el("p","Review note: "+x.note));
    if(x.supplemental_evidence)trace.append(el("p","Supplemental evidence: "+x.supplemental_evidence));
    if(x.closed_at)trace.append(el("p","Archived: "+x.closed_at));
    left.append(trace);
    return n;
  }),"No notices in this view.");
}
async function loadPanels(){
  const id=v.id, tab=v.section;
  if(!id||!["review","sources","approvals","research","library"].includes(tab)||document.hidden)return;
  if(v.agendaMode)return;
  const seq=++panelSeq;
  if(tab==="approvals")return loadApprovals(id,seq);
  if(tab==="research")return loadResearch(id,seq);
  if(tab==="library")return loadLibrary(id,seq);
  const q=tab==="review"?new URLSearchParams({status:$("review-filter").elements.status.value,
    query:$("review-filter").elements.query.value,offset:panelPage.review,limit:25}):
    new URLSearchParams({offset:panelPage.sources});
  try{
    const data=await api("/projects/"+id+"/"+tab+"?"+q);
    if(v.id!==id||v.section!==tab||seq!==panelSeq)return;
    if(tab==="review"){
      if(!data.items.length&&panelPage.review>0&&data.offset>=data.total){panelPage.review=0;void loadPanels();return;}
      changed("review-page",[data,v.console.paused],()=>renderReview(data));
    }else{
      changed("watch-page",[data,!!project()?.paused],()=>renderWatches(data));
    }
  }catch(e){
    if(v.id===id&&v.section===tab&&seq===panelSeq)
      tab==="review"?$("review-meta").textContent=e.message:say(e.message,true,"watch-error");
  }
}
const libraryLimits={files:10,bytes:8000};
let libraryOffset=0,libraryQuery="",libraryNext=null,libraryDetailState=null,libraryDetailSeq=0,libraryImportState=null;
const libraryOrigin=x=>({user:"My own notes",public:"Copied from public material",unknown:"Unknown or unattributed"})[x]||"Unspecified";
const libraryPath=(id,route)=>"/projects/"+id+"/"+route;
const libraryStatus=x=>({queued:"Waiting for analysis",processing:"Analyzing",analyzed:"Analyzed",ready:"Research ready",held:"Held for review",quarantined:"Held after stop",checked:"Checked by operator",archived:"Archived",pending:"Waiting for analysis"})[x]||human(x||"Stored");
async function loadLibrary(pid,seq){
  const q=new URLSearchParams({query:libraryQuery,offset:libraryOffset,kind:$("library-filter").elements.kind.value});
  try{
    const out=await api(libraryPath(pid,"library")+"?"+q);
    if(v.id!==pid||v.section!=="library"||seq!==panelSeq)return;
    const entries=out.items||[];
    const p=project();
    $("library-import-open").disabled=Boolean(v.console.paused||p?.paused||!p?.enabled||p?.mode!=="strict"||p?.review_only===false);
    if(!entries.length&&libraryOffset>0){libraryOffset=0;void loadPanels();return;}
    libraryNext=out.offset+out.limit<out.total?out.offset+out.limit:null;
    $("library-newest").disabled=libraryOffset===0;
    $("library-older").disabled=libraryNext===null;
    const meta=out.total?((out.offset+1)+"–"+(out.offset+entries.length)+" of "+out.total+" notes"):"No matching notes.";
    if($("library-meta").textContent!==meta)$("library-meta").textContent=meta;
    changed("library-rows",entries,()=>list("library-items",entries.map(x=>{
      const n=row(x.name,(x.kind||"txt").toUpperCase()+" · "+libraryOrigin(x.origin)+" · Revision "+x.revision+" · "+clock(x.created_ns),
        button("View note",()=>openLibraryItem(pid,x.id)));
      n.firstElementChild.append(badge(libraryStatus(x.state),"neutral"),el("p","SHA-256: "+x.sha256,"mono row-sub"));
      if(x.review_status&&x.review_status!=="open")n.firstElementChild.append(badge(libraryStatus(x.review_status),"neutral"));
      return n;
    }),"Import .txt, .md, or pasted text to start this project’s research history."));
  }catch(e){
    if(v.id===pid&&v.section==="library"&&seq===panelSeq){
      $("library-meta").textContent=e.message;
      $("library-older").disabled=true;
      delete v.keys["library-rows"];
      list("library-items",[],"Research notes could not be loaded.");
    }
  }
}
$("library-filter").addEventListener("submit",e=>{e.preventDefault();libraryQuery=e.currentTarget.elements.query.value;libraryOffset=0;void loadPanels();});
$("library-filter").elements.kind.addEventListener("change",()=>{libraryOffset=0;void loadPanels();});
$("library-newest").addEventListener("click",()=>{libraryOffset=0;void loadPanels();});
$("library-older").addEventListener("click",()=>{if(libraryNext!==null){libraryOffset=libraryNext;void loadPanels();}});
const libraryForm=$("library-import-form"), libraryInputs=libraryForm.elements;
$("library-upload-limits").textContent="Up to "+libraryLimits.files+" files, "+libraryLimits.bytes+" UTF-8 bytes per note. Only the selected filenames and contents are sent to the local service.";
function setLibraryMethod(){
  const file=libraryInputs.method.value==="files";
  $("library-files-block").hidden=!file;$("library-paste-block").hidden=file;
  libraryInputs.files.disabled=!file;libraryInputs.name.disabled=file;libraryInputs.text.disabled=file;
}
libraryInputs.method.addEventListener("change",setLibraryMethod);
$("library-import-open").addEventListener("click",()=>{
  if(!v.id)return;
  libraryImportState={id:v.id,sequence:0};
  libraryForm.reset();setLibraryMethod();
  $("library-project-scope").textContent="Project: "+(project()?.name||v.id)+". Saved only on this computer; cannot be promoted to a signed notice through this library.";
  say("",false,"library-import-status");
  $("library-import-dialog").showModal();
});
function validateLibraryText(text){
  if(!text.trim())throw Error("A note cannot be empty.");
  if(new TextEncoder().encode(text).byteLength>libraryLimits.bytes)throw Error("Each note must be at most "+libraryLimits.bytes+" UTF-8 bytes.");
  return text;
}
libraryForm.addEventListener("submit",async e=>{
  e.preventDefault();
  const selection=libraryImportState;
  if(!selection||selection.id!==v.id||$("library-import-submit").disabled)return;
  const pid=selection.id,origin=libraryInputs.source.value;
  $("library-import-submit").disabled=true;
  say("",false,"library-import-status");
  try{
    let items;
    if(libraryInputs.method.value==="files"){
      const chosen=Array.from(libraryInputs.files.files);
      if(!chosen.length||chosen.length>libraryLimits.files)throw Error("Select between 1 and "+libraryLimits.files+" files.");
      items=await Promise.all(chosen.map(async f=>{
        const kind=/\.(txt|md)$/i.exec(f.name)?.[1]?.toLowerCase();
        if(!kind||f.size>libraryLimits.bytes)throw Error("Use only .txt or .md files within the byte limit.");
        let text;
        try{text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer());}
        catch(_){throw Error("Every file must contain valid UTF-8 text.");}
        return {name:f.name,kind,text:validateLibraryText(text),origin};
      }));
    }else items=[{name:libraryInputs.name.value.trim(),kind:"txt",text:validateLibraryText(libraryInputs.text.value),origin}];
    if(!$("library-import-dialog").open||libraryImportState!==selection||v.id!==pid)return;
    const result=await api(libraryPath(pid,"library"),"POST",{items});
    if(libraryImportState!==selection||v.id!==pid)return;
    $("library-import-dialog").close();
    libraryOffset=0;libraryQuery="";$("library-filter").reset();
    const entries=Array.isArray(result.items)?result.items:[];
    const duplicate=entries.filter(x=>x.duplicate).length;
    const added=entries.length-duplicate;
    say(added+" new unverified "+(added===1?"note":"notes")+" stored."+(duplicate?" "+duplicate+" unchanged (already stored).":""));
    void loadPanels();
  }catch(err){
    if(libraryImportState===selection)say(err.message,true,"library-import-status");
  }finally{$("library-import-submit").disabled=false;}
});
function renderLibraryItem(st,x){
  const content=$("library-detail-content");
  content.replaceChildren(el("h3",x.name),el("p","Unverified · "+libraryOrigin(x.origin)+" · Revision "+x.revision+" · "+clock(x.created_ns),"hint"));
  if(x.reason)content.append(el("p","Research outcome: "+human(x.reason),"hint"));
  const advisory=x.advisory==="ALLOW"?"Worth human review":x.advisory==="HOLD"?"Model did not flag it":x.advisory?human(x.advisory):"Not available";
  approvalDetails(content,[["SHA-256",x.sha256,true],["Previous revision SHA-256",x.previous_sha256,true],["Status",libraryStatus(x.state)],
      ["Operator review",x.review_status==="open"?"Open":libraryStatus(x.review_status)],
      ["Intake channel",x.channel==="local_inbox"?"Explicitly enabled local inbox":"Browser import"],["Advisory assessment",advisory]]);
  if(x.previous_id)content.append(button("Open previous revision",()=>openLibraryItem(st.pid,x.previous_id)));
  if(x.delta?.new_observations?.length||x.delta?.no_longer_present?.length){
    const diff=el("details",null,"receipt");diff.append(el("summary","Changes from earlier research"));
    for(const [key,prefix] of [["new_observations","New"],["no_longer_present","No longer present"]])
      for(const clue of x.delta[key]||[])if(Array.isArray(clue))diff.append(el("p",prefix+" · "+human(clue[0])+": "+clue[2]));
    content.append(diff);
  }
  if(Array.isArray(x.conflicts)&&x.conflicts.length){
    const conflicts=el("section");
    conflicts.append(el("h3","Potential disagreements"),el("p","These are unverified statements. Check the sources before relying on them.","hint"));
    for(const c of x.conflicts||[]){
      conflicts.append(el("p",c.value+" vs "+c.other_value));
      if(c.other_sha256)conflicts.append(el("p","Other notice SHA-256: "+c.other_sha256,"mono"));
      if(c.other_id)conflicts.append(button("Open other source",()=>openLibraryItem(st.pid,c.other_id)));
    }
    content.append(conflicts);
  }
  if(Array.isArray(x.tasks)&&x.tasks.length){
    const tasks=el("ul");
    for(const task of x.tasks)if(typeof task==="string")tasks.append(el("li",task));
    content.append(el("h3","What to check"),tasks);
  }
  const findings=Array.isArray(x.findings)?x.findings:[];
  if(findings.length){
    content.append(el("h3","Extracted clues (unverified)"));
    for(const f of findings){
      const detail=el("details",null,"receipt");detail.append(el("summary",[human(f.kind),f.value,"line "+f.line].filter(Boolean).join(" · ")));
      if(f.quote)detail.append(el("blockquote",f.quote));
      if(f.line_sha256)detail.append(el("p","Line SHA-256: "+f.line_sha256,"mono"));
      content.append(detail);
    }
  }
  content.append(el("h3","Original text"),el("pre",x.text||"","library-original"));
  st.note=x.id;
  $("library-export").disabled=false;
  const disabled=v.console.paused||project()?.paused||!project()?.enabled||!["ready","quarantined"].includes(x.state);
  $("library-mark-checked").disabled=disabled||["checked","archived"].includes(x.review_status);
  $("library-archive").disabled=disabled||x.review_status==="archived";
}
async function openLibraryItem(pid,note){
  const st={pid,note,seq:++libraryDetailSeq};
  libraryDetailState=st;
  const dlg=$("library-detail-dialog");
  for(const name of ["library-export","library-mark-checked","library-archive"])$(name).disabled=true;
  $("library-detail-content").replaceChildren();
  $("library-detail-status").textContent="Loading local note…";
  if(!dlg.open)dlg.showModal();
  try{
    const x=await api(libraryPath(pid,"library-item")+"?"+new URLSearchParams({id:note}));
    if(libraryDetailState!==st||!dlg.open||v.id!==pid)return;
    $("library-detail-status").textContent="Research only. Checking or archiving does not verify a publisher, approve a change, or edit a calendar.";
    renderLibraryItem(st,x);
  }catch(e){if(libraryDetailState===st&&dlg.open)$("library-detail-status").textContent=e.message;}
}
async function downloadLibrary(pid,note=null){
  const route=libraryPath(pid,"library-export")+(note?"?"+new URLSearchParams({id:note}):"");
  const r=await fetch("/api"+route,{mode:"same-origin",cache:"no-store",headers:{"X-Revision-CSRF":v.csrf||""},signal:AbortSignal.timeout(10000)});
  if(!r.ok)throw Error("Could not download the stored research.");
  if(v.id!==pid)return;
  const blob=URL.createObjectURL(await r.blob()),link=el("a");
  link.href=blob;link.download=note?"revision-watch-research-note.md":"revision-watch-research-library.md";document.body.append(link);link.click();link.remove();
  setTimeout(()=>URL.revokeObjectURL(blob),1000);
}
$("library-export").addEventListener("click",async()=>{
  const st=libraryDetailState;if(!st||st.pid!==v.id)return;
  try{await downloadLibrary(st.pid,st.note);}
  catch(e){if(libraryDetailState===st)$("library-detail-status").textContent=e.message;}
});
$("library-export-all").addEventListener("click",async()=>{
  const pid=v.id;if(!pid)return;
  try{await downloadLibrary(pid);}
  catch(e){if(v.id===pid)say(e.message,true);}
});
async function markLibrary(status){
  const st=libraryDetailState;if(!st||st.pid!==v.id)return;
  const current=$("library-"+(status==="checked"?"mark-checked":"archive"));
  current.disabled=true;
  try{
    await api(libraryPath(st.pid,"library-item"),"POST",{id:st.note,status});
    if(libraryDetailState===st&&$("library-detail-dialog").open)await openLibraryItem(st.pid,st.note);
    void loadPanels();
  }catch(e){
    if(libraryDetailState===st){$("library-detail-status").textContent=e.message;current.disabled=false;}
  }
}
$("library-mark-checked").addEventListener("click",()=>void markLibrary("checked"));
$("library-archive").addEventListener("click",()=>void markLibrary("archived"));
let researchBefore="", researchNext=null;
function researchEvidence(trace,description,digest,line,lineHash,excerpt,truncated){
  const details=el("details",null,"receipt");
  details.append(el("summary",description));
  if(excerpt!==null&&excerpt!==undefined)details.append(el("blockquote",excerpt+(truncated?" …":"")));
  details.append(el("p","Notice SHA-256: "+digest,"mono"),el("p","Trace: "+trace,"mono"));
  if(lineHash)details.append(el("p","Source line "+line+" SHA-256: "+lineHash,"mono"));
  else details.append(el("p","The original line could not be verified. Do not use this candidate as evidence.","hint"));
  return details;
}
async function loadResearch(id,seq){
  const filters=$("research-filter").elements, kind=filters.kind.value;
  const params=new URLSearchParams({kind,status:kind==="tasks"?filters.status.value:"all",before:researchBefore});
  try{
    const data=await api("/projects/"+id+"/research?"+params);
    if(v.id!==id||v.section!=="research"||seq!==panelSeq)return;
    researchNext=data.before;
    $("research-newest").disabled=!researchBefore;
    $("research-older").disabled=!researchNext;
    const meta=data.counts.open_tasks+" open / "+data.counts.tasks+" tasks · "+data.counts.conflicts+" disagreements"
      +(data.paused?" · Research paused. Existing receipts stay available.":"")
      +(data.counts.refreshed_ns?" · Last collected "+clock(data.counts.refreshed_ns):"");
    if($("research-meta").textContent!==meta)$("research-meta").textContent=meta;
    changed("research-results",data.items,()=>list("research-items",data.items.map(x=>{
      const sub=x.label+" · "+x.field+" · previous "+fmt(x.previous);
      if(data.kind==="conflicts"){
        const n=row("Two different proposed dates",sub,badge("Unresolved evidence","neutral"));
        n.firstElementChild.append(el("p",fmt(x.first_proposed)+" vs "+fmt(x.later_proposed),"resolution"),
          el("p","Historical notices propose different dates from the same previous date. This is not a ranking or a finding of authority.","hint"),
          researchEvidence(x.first_run,"Review earlier receipt",x.first_sha256,x.first_line,x.first_line_sha256,x.first_excerpt,x.first_clipped),
          researchEvidence(x.later_run,"Review later receipt",x.later_sha256,x.later_line,x.later_line_sha256,x.later_excerpt,x.later_clipped));
        return n;
      }
      const [title,guide]=reasonFor(x.hold_reason);
      const n=row("Verify proposed date",sub,badge(x.review_status==="open"?"Open":"Archived","neutral"));
      n.firstElementChild.append(el("p","Proposed "+fmt(x.proposed),"resolution"),el("p",title+" · "+guide,"hint"),
        el("p","Model assessment: "+human(x.doubt)+" (advisory only)","hint"),
        researchEvidence(x.run,"View notice receipt",x.notice_sha256,x.source_line,x.source_sha256,x.excerpt,x.excerpt_truncated));
      return n;
    }),data.mode==="strict"?"No research records in this view.":"Research triage is for verified publisher projects."));
  }catch(e){
    if(v.id===id&&v.section==="research"&&seq===panelSeq){
      $("research-meta").textContent=e.message;
      $("research-older").disabled=true;
      delete v.keys["research-results"];
      list("research-items",[],"Research could not be loaded.");
    }
  }
}
const researchFilters=$("research-filter").elements;
$("research-filter").addEventListener("submit",e=>e.preventDefault());
for(const name of ["kind","status"])researchFilters[name].addEventListener("change",()=>{
  researchFilters.status.disabled=researchFilters.kind.value!=="tasks";
  researchBefore="";void loadPanels();
});
$("research-newest").addEventListener("click",()=>{researchBefore="";void loadPanels();});
$("research-older").addEventListener("click",()=>{if(researchNext){researchBefore=researchNext;void loadPanels();}});
let researchBriefID=null;
function renderBrief(data){
  const content=$("research-brief-content"), status=$("research-brief-status"), s=data.snapshot;
  content.replaceChildren();
  researchBriefID=s?.id??null;
  $("research-brief-export").disabled=!s;
  const paused=data.collection_paused||!data.active_registered_scope;
  status.textContent=!s?"No brief has been collected yet.":paused
    ?"Historical snapshot. Collection is stopped or no enabled verified calendar fields are available."
    :"Snapshot collected "+clock(s.created_ns)+" · Seven-day window starts "+fmt(s.window_from)+".";
  if(!s)return;
  const calendar=s.registered_calendar, candidates=s.unconfirmed_research;
  const section=(title,note,entries,entry)=>{
    const block=el("section",null,"brief-summary");
    block.append(el("h3",title),el("p",note,"hint"));
    if(!entries.length)block.append(el("p","No upcoming entries in this snapshot."));
    else {
      const list=el("ul");
      for(const x of entries)list.append(el("li",entry(x)));
      block.append(list);
    }
    content.append(block);
  };
  section("Registered calendar dates",calendar.total_fields+" tracked fields across "+calendar.total_projects+" active verified projects.",
    calendar.upcoming,x=>fmt(x.registered_at)+" · "+x.project+" / "+x.label+" / "+x.field);
  section("Unconfirmed research candidates",candidates.open_receipts+" open of "+candidates.candidate_receipts+" receipts · "+candidates.historical_disagreements+" historical disagreements.",
    candidates.upcoming_candidates,x=>fmt(x.proposed)+" proposed · "+x.project+" / "+x.label+" / "+x.field);
  if(candidates.library){
    const lib=candidates.library, section=el("section",null,"brief-summary");
    section.append(el("h3","Unverified research library"),el("p",lib.ready+" analyzed of "+lib.documents+" notes · research only","hint"));
    for(const x of (lib.recent||[])){
      const record=el("details",null,"receipt");
      record.append(el("summary",x.project_name+" / "+x.name+" · Revision "+x.revision+" · "+x.candidate_count+" clues"));
      if(x.first_quote)record.append(el("blockquote",x.first_quote));
      record.append(el("p","Notice SHA-256: "+x.sha256,"mono"));
      section.append(record);
    }
    content.append(section);
  }
  content.append(el("p","The JSON retains exact timestamps, labels, scope and trace IDs. Bounded lists may not include all records.","hint"));
}
$("research-brief-open").addEventListener("click",async()=>{
  const doc=$("research-brief-dialog");
  researchBriefID=null;
  $("research-brief-export").disabled=true;
  $("research-brief-content").replaceChildren();
  $("research-brief-status").textContent="Loading stored snapshot…";
  doc.showModal();
  try{const data=await api("/research-brief");if(doc.open)renderBrief(data);}
  catch(e){if(doc.open)$("research-brief-status").textContent=e.message;}
});
$("research-brief-export").addEventListener("click",async()=>{
  const id=researchBriefID;
  if(!id)return;
  try{
    const r=await fetch("/api/research-brief?download=1&id="+id,{cache:"no-store",mode:"same-origin",
      headers:{"X-Revision-CSRF":v.csrf||""},signal:AbortSignal.timeout(10000)});
    if(!r.ok)throw Error("Could not download this stored snapshot.");
    const blob=URL.createObjectURL(await r.blob()), link=el("a");
    link.href=blob;link.download="revision-watch-research-brief.json";document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(blob),1000);
  }catch(e){$("research-brief-status").textContent=e.message;}
});
$("research-brief-markdown").addEventListener("click",async()=>{
  try{
    const r=await fetch("/api/research-brief?markdown=1",{mode:"same-origin",cache:"no-store",
      headers:{"X-Revision-CSRF":v.csrf||""},signal:AbortSignal.timeout(10000)});
    if(!r.ok)throw Error("Could not export the latest workspace brief.");
    const url=URL.createObjectURL(await r.blob()),link=el("a");
    link.href=url;link.download="revision-watch-research-brief.md";document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }catch(e){$("research-brief-status").textContent=e.message;}
});
const approvalLabels={active:"Active",consumed:"Used in a revision",revoked:"Revoked",expired:"Expired",stale:"Baseline changed","not-effective":"Not yet effective"};
let approvalQuery="";
const approvalUTC=secs=>typeof secs==="number"?new Date(secs*1000).toISOString().replace("T"," ").replace(".000Z"," UTC"):"—";
function approvalDetails(target,fields){
  const dl=el("dl",null,"approval-details");
  for(const [key,value,mono] of fields){
    if(value===undefined||value===null)continue;
    dl.append(el("dt",key),el("dd",String(value),mono?"mono":""));
  }
  target.append(dl);
}
async function loadApprovals(id,seq){
  const filters=$("approval-filter").elements;
  changed("approval-fields",fs(project()),()=>{
    const selected=filters.field.value;
    filters.field.replaceChildren(new Option("All fields", ""),...fs(project()).map(f=>new Option(f.label+" · "+f.field,fieldID(f))));
    if([...filters.field.options].some(x=>x.value===selected))filters.field.value=selected;
  });
  const q=new URLSearchParams({q:approvalQuery,status:filters.status.value,field:filters.field.value,page:panelPage.approvals});
  try{
    const data=await api("/projects/"+id+"/approvals?"+q);
    if(v.id!==id||v.section!=="approvals"||seq!==panelSeq)return;
    if(!data.items.length&&data.page>1){
      panelPage.approvals=Math.max(1,Math.ceil(data.total/data.limit));void loadPanels();return;
    }
    $("approval-meta").textContent=data.total?((data.page-1)*data.limit+1)+"–"+Math.min(data.page*data.limit,data.total)+" of "+data.total+(data.total>data.browse_limit?" · Refine your search to see older records.":""):"No matching approval records.";
    $("approval-prev").disabled=data.page<=1;
    $("approval-next").disabled=!data.more;
    changed("approval-results",data,()=>list("approval-items",data.items.map(x=>{
      const n=row(x.reference,x.label+" · "+x.field+" · baseline revision "+x.revision,button("View evidence",()=>openApprovalRecord(x.id)));
      n.firstElementChild.append(badge(approvalLabels[x.status]||human(x.status)));
      if(x.archived)n.firstElementChild.append(badge("Archived","neutral"));
      n.firstElementChild.append(el("p",fmt(x.old)+" → "+fmt(x.new),"resolution"),
        el("p","Effective "+approvalUTC(x.effective)+" · Expires "+approvalUTC(x.expires),"resolution"));
      return n;
    }),data.mode==="strict"?"No records match this view.":"Sandbox projects do not use independent approval records."));
  }catch(e){
    if(v.id===id&&v.section==="approvals"&&seq===panelSeq){
      $("approval-meta").textContent=e.message;
      $("approval-prev").disabled=$("approval-next").disabled=true;
      delete v.keys["approval-results"];
      list("approval-items",[],"Approval records could not be loaded.");
    }
  }
}
let approvalDialogSeq=0;
async function approvalDialog(title,path,render){
  const id=v.id,version=++approvalDialogSeq;
  const dlg=$("approval-dialog"),body=$("approval-dialog-body");
  $("approval-dialog-title").textContent=title;
  body.replaceChildren(el("p","Loading local evidence…"));
  if(!dlg.open)dlg.showModal();
  try{
    const data=await api("/projects/"+id+path);
    if(v.id!==id||!dlg.open||approvalDialogSeq!==version)return;
    body.replaceChildren();
    render(body,data);
  }catch(e){
    if(v.id===id&&dlg.open&&approvalDialogSeq===version)body.replaceChildren(el("p",e.message));
  }
}
function openApprovalRecord(id){
  return approvalDialog("Approval evidence","/approval?"+new URLSearchParams({id}), (body,x)=>{
    body.append(el("h3",x.reference),badge(approvalLabels[x.status]||human(x.status)));
    if(x.archived)body.append(badge("Archived","neutral"));
    const proof=x.evidence_integrity?"Stored artifact bytes match this hash.":"Stored artifact did not verify against this hash.";
    body.append(el("p",proof,"hint"));
    approvalDetails(body,[["Deadline field",x.label+" · "+x.field],["Approved previous date",fmt(x.old)],["Approved new date",fmt(x.new)],
      ["Approved baseline revision",x.revision],["Current baseline revision",x.current_revision],["Current baseline date",fmt(x.current)],
      ["Effective",approvalUTC(x.effective)],["Expires",approvalUTC(x.expires)],["Recorded",approvalUTC(x.registered)],["Revoked",x.revoked?approvalUTC(x.revoked):null],
      ["Archived (terminal)",x.archived?approvalUTC(x.archived):null],["Original decision SHA-256",x.digest,true],["Decision status",x.decision_status],["Issuer label (operator-recorded)",x.issuer],
      ["Approved at (operator-recorded)",x.approved_at?approvalUTC(x.approved_at):null],["Used by notice trace",x.consumed_run,true]]);
    body.append(el("p","The issuer label is an operator-recorded claim, not a separately verified cryptographic author identity. An active record alone never authorizes a write.","hint"));
  });
}
const approvalMatchLabels={
  consumed_by_this_run:"This revision used the recorded approval.",
  admitted_at_intake:"An approval was recorded at intake; this does not establish current eligibility.",
  no_exact_candidate:"There is no parsed exact candidate to compare.",
  candidate_baseline_changed:"The candidate’s current baseline has changed.",
  independent_approval_verified:"The stored candidate matches a currently active approval. This comparison does not admit, authorize, or replay a notice.",
  independent_approval_required:"No active approval matches the candidate’s current baseline.",
  independent_approval_date_mismatch:"The approval and candidate propose different new dates.",
  independent_approval_ambiguous:"More than one active decision covers this baseline. The match remains unresolved.",
  independent_approval_same_artifact:"The notice and decision evidence cannot be the same artifact.",
};
function openApprovalMatch(run){
  return approvalDialog("Approval match","/approval-match?"+new URLSearchParams({run}),(body,x)=>{
    body.append(el("p",approvalMatchLabels[x.match_status]||"No independent approval match is available."),
      el("p","Read-only comparison. An exact match alone does not grant write authority; it cannot change or replay an existing notice.","hint"));
    if(x.workspace_review_only)body.append(el("p","Verified projects in this workspace do not change formal dates.","hint"));
    approvalDetails(body,[["Deadline field",x.label+" · "+x.field],["Notice outcome",human(x.state)],["Outcome reason",human(x.reason)],
      ["Current baseline",fmt(x.current)],["Current revision",x.current_revision],["Previous date",x.old?fmt(x.old):null],["Proposed date",x.new?fmt(x.new):null],
      ["Model assessment (advisory)",x.candidate_assessment?human(x.candidate_assessment):null],["Approval at intake",x.admitted_reference],["Notice SHA-256",x.notice_sha256,true]]);
    if(x.admitted_approval_id||x.current_match_id)body.append(button("View approval evidence",()=>openApprovalRecord(x.admitted_approval_id||x.current_match_id)));
    if(x.admitted_approval_id&&x.current_match_id&&x.admitted_approval_id!==x.current_match_id)
      body.append(button("View currently matching record",()=>openApprovalRecord(x.current_match_id)));
  });
}
$("approval-filter").addEventListener("submit",e=>{e.preventDefault();approvalQuery=e.currentTarget.elements.q.value;panelPage.approvals=1;void loadPanels();});
for(const name of ["status","field"])$("approval-filter").elements[name].addEventListener("change",()=>{panelPage.approvals=1;void loadPanels();});
$("approval-prev").addEventListener("click",()=>{panelPage.approvals=Math.max(1,panelPage.approvals-1);void loadPanels();});
$("approval-next").addEventListener("click",()=>{panelPage.approvals++;void loadPanels();});
function renderWatches(data){
  const p=project();
  $("watch-add").disabled=!!(p?.paused||v.console.paused||data.sources.length>=3);
  $("watch-prev").disabled=panelPage.sources===0;
  $("watch-next").disabled=!data.more;
  list("watch-sources",data.sources.map(x=>{
    const b=button(x.enabled?"Pause":"Enable",async()=>{
      try{await api("/projects/"+p.id+"/source-state","POST",{source_id:x.id,enabled:!x.enabled});say("",false,"watch-error");await loadPanels();}
      catch(e){say(e.message,true,"watch-error");}
    });
    b.disabled=!!(p?.paused||v.console.paused||["fetching","cancelling"].includes(x.state)||x.code==="snapshot_limit");
    return row(x.url,[human(x.state),watchLabel(x.code), "Every "+(x.seconds/60)+" min",
       x.checked&&("Last checked "+new Date(x.checked*1000).toLocaleString()),
       x.enabled&&x.due&&("Next eligible check "+new Date(x.due*1000).toLocaleString()),
       x.consecutive_failures&&("Consecutive failures: "+x.consecutive_failures)].filter(Boolean).join(" · "),b);
  }),"No public sources configured for this project.");
  list("watch-items",data.items.map(x=>{
    const controls=el("div",null,"field-ops");
    controls.append(button("Open evidence",()=>void openSnapshot(x.seq)));
    if(x.decision.startsWith("needs_review_")&&!x.outcome){
      const review=button("Close review",()=>openReview(x,true));review.disabled=v.console.paused;controls.append(review);
    }
    if(x.outcome)controls.append(badge(x.outcome==="recorded"?"Findings archived":"Dismissed","neutral"));
    const n=row(watchLabel(x.decision),x.url+" · "+new Date(x.fetched*1000).toLocaleString(),controls);
    const info=el("details",null,"receipt");
    info.append(el("summary","View changed excerpt"),el("blockquote",x.excerpt),el("p","SHA-256: "+x.sha,"mono"));
    if(x.note)info.append(el("p","Review note: "+x.note));
    n.firstElementChild.append(info);
    return n;
  }),"No source evidence yet.");
}
async function openSnapshot(seq){
  const id=v.id;
  try{
    const data=await api("/projects/"+id+"/snapshot?seq="+seq);
    if(id!==v.id)return;
    $("snapshot-meta").textContent=data.url+" · "+new Date(data.fetched*1000).toLocaleString()+" · SHA-256 "+data.sha256;
    $("snapshot-text").textContent=data.text;
    $("snapshot-dialog").showModal();
  }catch(e){say(e.message,true,"watch-error");}
}
$("review-filter").addEventListener("submit",e=>{e.preventDefault();panelPage.review=0;void loadPanels();});
$("review-filter").elements.status.addEventListener("change",()=>{panelPage.review=0;void loadPanels();});
$("review-prev").addEventListener("click",()=>{panelPage.review=Math.max(0,panelPage.review-25);void loadPanels();});
$("review-next").addEventListener("click",()=>{panelPage.review+=25;void loadPanels();});
$("watch-prev").addEventListener("click",()=>{panelPage.sources=Math.max(0,panelPage.sources-20);void loadPanels();});
$("watch-next").addEventListener("click",()=>{panelPage.sources+=20;void loadPanels();});
$("snapshot-close").addEventListener("click",()=>$("snapshot-dialog").close());
$("review-cancel").addEventListener("click",()=>$("review-dialog").close());
$("watch-cancel").addEventListener("click",()=>$("watch-dialog").close());
$("watch-add").addEventListener("click",()=>{$("watch-form").reset();say("",false,"watch-form-error");$("watch-dialog").showModal();});
$("watch-form").addEventListener("submit",async e=>{
  e.preventDefault();const f=e.currentTarget;
  await mutate("/projects/"+v.id+"/sources","POST",{url:f.elements.url.value,seconds:Number(f.elements.seconds.value)},
    "Read-only source enabled.","watch-form-error","watch-dialog");
});
$("review-form").addEventListener("submit",async e=>{
  e.preventDefault();const f=e.currentTarget, x=selectedReview;
  if(!x||x.id!==v.id)return;
  const payload={outcome:f.elements.outcome.value,note:f.elements.note.value};
  if(x.seq!==null){
    await mutate("/projects/"+x.id+"/observation-review","POST",{...payload,seq:x.seq},
      "Observation archived. No publisher identity or deadline permission changed.","review-form-error","review-dialog");
    return;
  }
  await mutate("/projects/"+x.id+"/review","POST",{...payload,run:x.run,supplemental_evidence:f.elements.evidence.value},
    "Review archived. Deadline and permission unchanged.","review-form-error","review-dialog");
});

let advanceField=null;
function openAdvance(f){
  advanceField={project:v.id,field:fieldID(f)};
  $("advance-form").reset();
  $("advance-label").textContent=f.label+" · "+human(f.field);
  say("",false,"advance-error");
  $("advance-dialog").showModal();
}
$("advance-cancel").addEventListener("click",()=>$("advance-dialog").close());
$("advance-form").addEventListener("submit",async e=>{
  e.preventDefault();
  if(!advanceField||advanceField.project!==v.id)return;
  await mutate("/projects/"+v.id+"/advance","POST",{field_id:advanceField.field,enabled:true,
    ttl_seconds:Number(e.currentTarget.elements.ttl.value)},
    "Temporary one-use advance grant recorded.","advance-error","advance-dialog");
});
$("workbench-open").addEventListener("click",()=>{
  v.epoch++;v.agendaMode=true;v.keys={};say("");render();void refresh(true);
});
$("agenda-window").addEventListener("change",renderAgenda);
function renderAgenda(){
  const a=v.agenda;if(!a)return;
  say("",false,"agenda-error");
  const filter=$("agenda-window").value;
  const now=Date.parse(a.generated_at), later=now+30*24*3600*1000;
  const soon=r=>Date.parse(r.current)>=now&&Date.parse(r.current)<=later;
  const dates=a.dates.filter(r=>filter==="all"||filter==="upcoming"&&soon(r)||filter==="past"&&Date.parse(r.current)<now);
  $("agenda-soon").textContent=a.dates.filter(soon).length;
  $("agenda-notices").textContent=a.open_notices;
  $("agenda-observations").textContent=a.open_observations;
  changed("agenda-lists",[dates,a.recent_changes],()=>{
    list("agenda-dates",dates.map(r=>row(r.label+" · "+human(r.field),
      r.project+(r.mode==="sandbox"?" · Test sandbox":"")+(r.paused?" · Stopped":"")+"\n"+fmt(r.current)+" · Revision "+r.revision,
      button("Open",()=>pick(r.project_id)))),"No milestones in this window.");
    list("agenda-changes",a.recent_changes.map(r=>row(r.label+" · "+human(r.field),r.project+
      "\n"+fmt(r.previous)+" → "+fmt(r.current),button("Open",()=>pick(r.project_id)))),"No confirmed changes yet.");
  });
}
void refresh();window.setInterval(()=>{if(!document.hidden)void refresh();},1000);
