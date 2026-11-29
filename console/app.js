"use strict";
const $ = id => document.getElementById(id);
const v = {csrf:null, console:{paused:false,busy:false}, projects:[], id:null, detail:null, section:"overview", busy:false, stopping:false, epoch:0, loading:false, keys:{}};
const project = () => v.detail?.project;
const fs = p => p?.fields || [];
const fieldID = f => f.id || f.field_id;
const held = d => (d.pending||[]).filter(x=>!["queued","processing","cancelling"].includes(x.state));
const fmt = value => value ? String(value).replace("T"," · ") : "—";
const human = value => String(value || "").replace(/[_-]/g," ").replace(/^./,x=>x.toUpperCase());
const stopHint="Old queued notices are not replayed. Clear the stop, then enable fresh intake in Settings.";
const reasons={
  source_authentication_required:["No publisher signature","Find the official source, then import a fresh notice signed by the enrolled publisher. Pasting text cannot authorize a change."],
  nonoperative_notice_context:["Not an operative notice","Wait for the actual published decision. A signed draft or rehearsal cannot change the deadline."],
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
for(const b of document.querySelectorAll("[data-section]"))b.addEventListener("click",()=>setSection(b.dataset.section));
for(const b of document.querySelectorAll("[data-close]"))b.addEventListener("click",()=>$(b.dataset.close).close());
async function api(path,method="GET",body={}) {
  const options={method,cache:"no-store",mode:"same-origin",signal:AbortSignal.timeout(10000)};
  if(method!=="GET"){
    options.headers={"Content-Type":"application/json","X-Revision-CSRF":v.csrf||""};
    options.body=JSON.stringify(body);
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
function pick(id) {v.epoch++;v.id=id;v.detail=null;v.keys={};setSection("overview");say("");render();void refresh();}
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
  $("empty").hidden=!!p||!!v.id;
  $("project-view").hidden=!p;
  $("stop").disabled=!v.csrf||v.stopping||v.console.paused;
  $("global-paused").hidden=!v.console.paused;
  $("recover-all").disabled=v.console.busy||v.busy;
  $("new-rail").disabled=!v.csrf||v.console.paused;
  $("new-main").disabled=!v.csrf||v.console.paused||v.busy;
  $("load-main").disabled=!v.csrf||v.console.paused||v.busy;
  $("load-example").hidden=!v.projects.length||v.projects.some(p=>p.built_in);
  $("load-example").disabled=!v.csrf||v.console.paused||v.busy;
  $("crumb").textContent=p?.name||(v.id?"Loading project":"Overview");
  if(!p)return;
  $("title").textContent=p.name;
  $("mode").textContent=p.mode==="sandbox"?"TEST SANDBOX · SYNTHETIC PUBLISHER":"VERIFIED PUBLISHER WORKSPACE";
  $("summary").textContent=p.mode==="sandbox"?"Test the real agent with isolated synthetic notices.":"Track deadlines from notices signed by your enrolled publisher.";
  $("paused").hidden=!p.paused;
  $("recover").hidden=!p.paused || v.console.paused || d.recover_supported===false;
  $("recover").disabled=v.busy||!!p.busy;
  $("submit-open").disabled=v.busy||p.paused;
  $("field-count").textContent=fields.length;
  $("pending-count").textContent=held(d).length;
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
    row(f.label,human(f.field)+" · "+fmt(f.current || f.baseline)+"   ·   Revision "+(f.revision||f.version||1),badge(f.enabled&&p.enabled&&!p.paused?"Extensions allowed":"Read only",f.enabled&&p.enabled&&!p.paused?"":"neutral"))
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
    if(c.run)info.append(el("p","Trace: "+c.run,"mono"));
    n.firstElementChild.append(info);
    return n;
  }),"No changes yet. An issued, signed notice can create the first revision."));
  changed("pending",d.pending,()=>list("pending",held(d).map(x=>{
    const [label,guide]=reasonFor(x.reason);
    const n=row(label,[x.field_label||x.label,x.field&&human(x.field)].filter(Boolean).join(" · "),badge(human(x.state||"held"),"neutral"));
    const left=n.firstElementChild;
    left.append(el("p",guide,"resolution"));
    const trace=el("details",null,"receipt");
    trace.append(el("summary","View trace reference"),el("p",[x.sha256||x.digest,x.run].filter(Boolean).join(" · "),"mono"));
    left.append(trace);
    return n;
  }),"No notices need review. Unsigned, uncertain or rejected notices appear here."));
  changed("events",d.events,()=>list("events",(d.events||[]).map(x=>{
    const step=x.step||x.event||x.state;
    const words={console_stop_accepted:"Workspace stop accepted",model_started:"Local model started",model_result:"Local model returned",policy:"Scope and date check",started:"Notice processing started",queued:"Signed notice queued",committed:"Deadline updated",stop_accepted:"Project stop accepted"};
    const label=x.reason?reasonFor(x.reason)[0]:"";
    const n=row(words[step]||human(step),[label,x.verdict&&("Model: "+x.verdict),x.verified_worker_exit===true?("Worker exit verified"+(x.stop_to_verified_exit_ms!=null?" ("+x.stop_to_verified_exit_ms+" ms)":"")):"",clock(x.stamp)].filter(Boolean).join(" · "),x.sequence||x.seq?badge("#"+(x.sequence||x.seq),"neutral"):null);
    if(x.run){
      const link=el("details",null,"receipt");
      link.append(el("summary","View trace reference"),el("p",x.run,"mono"));
      n.firstElementChild.append(link);
    }
    return n;
  }),"No events have been recorded."));
  changed("settings",[p, v.busy],()=>{
    const rows=[row("Publisher identifier",p.source,p.mode==="sandbox"?badge("Sandbox"):null),
      row("Project processing","Enabling permits only scoped extensions from the enrolled publisher. Disabling preserves history.",button(p.enabled?"Disable":"Enable",()=>action("permissions",{enabled:!p.enabled},"Project permission updated.")))];
    for(const f of fields){
      const b=button(f.enabled?"Revoke write":"Authorize write",()=>action("permissions",{enabled:!f.enabled,field_id:fieldID(f)},"Field permission updated."));
      b.disabled=v.busy||p.paused;
      rows.push(row(f.label+" · "+human(f.field),(f.enabled?"Only an extension of this exact deadline is allowed.":"No writes to this deadline.")+"\nField ID: "+fieldID(f),b,true));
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
    const id=v.id;
    const detail=id?await api("/projects/"+id):null;
    if(epoch!==v.epoch||id!==v.id)return;
    v.detail=detail;
    $("connection").textContent="Local";
    $("connection").className="badge";
    render();
  }catch(e){
    if(epoch!==v.epoch)return;
    $("connection").textContent="Disconnected";
    $("connection").className="badge red";
    if(!v.detail)say("Cannot connect to the local service. Check that it is running, then refresh.",true);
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
void refresh();window.setInterval(()=>{if(!document.hidden)void refresh();},650);
