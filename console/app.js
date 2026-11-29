"use strict";
const $ = id => document.getElementById(id);
const v = {csrf:null, console:{paused:false,busy:false}, projects:[], id:null, detail:null, section:"overview", busy:false, stopping:false, epoch:0, loading:false, keys:{}};
const project = () => v.detail?.project;
const fs = p => p?.fields || [];
const fieldID = f => f.id || f.field_id;
const held = d => (d.pending||[]).filter(x=>!["queued","processing","cancelling"].includes(x.state));
const fmt = value => value ? String(value).replace("T"," · ") : "—";
const human = value => String(value || "").replace(/[_-]/g," ").replace(/^./,x=>x.toUpperCase());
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
  const response=await fetch("/api"+path,options);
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
  $("new-main").disabled=!v.csrf||v.console.paused;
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
  $("agent-hint").textContent=p.paused?"Stop state stored locally":(d.queue_count?d.queue_count+" queued":d.worker_status==="exited"?"Restart the local service":d.model_ready?"Local runtime":"See the setup instructions");
  const last=(d.events||[]).find(x=>["queued","started","model_started","model_result","hold","cancelled","committed"].includes(x.step));
  $("latest-action").textContent=last?({queued:"Latest: signed notice queued",started:"Latest: checking notice",model_started:"Latest: local model running",model_result:"Latest model decision: "+(last.verdict||"unavailable"),hold:"Latest: notice held",cancelled:"Latest: processing cancelled",committed:"Latest: deadline committed"}[last.step]):"";
  const live=$("sample-live");
  const latest=$("latest-action").textContent;
  if(live.textContent!==latest)live.textContent=latest;
  $("edit-open").hidden=false;
  $("project-stop").disabled=p.paused||v.stopping;
  $("sample-area").hidden=p.mode!=="sandbox";
  $("sample").disabled=!!(v.busy||p.paused||!d.model_ready||p.enabled===false||!fields.some(f=>f.enabled));
  changed("fields",[fields,p.paused,v.busy],()=>list("fields",fields.map(f=>
    row(f.label,human(f.field)+" · "+fmt(f.current || f.baseline)+"   ·   Revision "+(f.revision||f.version||1),badge(f.enabled&&p.enabled&&!p.paused?"Write authorized":"Read only",f.enabled&&p.enabled&&!p.paused?"":"neutral"))
  ),"No deadline fields."));
  changed("changes",d.changes,()=>list("changes",(d.changes||[]).map(c=>{
    const f=fields.find(f=>fieldID(f)===(c.field_id||c.field));
    const evidence=c.evidence_line||c.line;
    const digest=c.sha256||c.source_digest;
    return row((f?.label||c.label||"Deadline")+" · revision "+(c.revision||c.version),
      fmt(c.previous||c.old)+"  →  "+fmt(c.current||c.updated||c.new)+(evidence?"\nEvidence line "+evidence+": "+(c.evidence||""):"")+
      (digest?"\nSHA-256: "+digest:"")+(c.run?"\nTrace: "+c.run:""),badge("Committed"),true);
  }),"No authorized changes have been committed."));
  changed("pending",d.pending,()=>list("pending",held(d).map(x=>row(human(x.reason||x.state||"held"),[x.field_label||x.label,x.sha256||x.digest,x.run].filter(Boolean).join(" · "),badge(human(x.state||"held"),"neutral"))),"Nothing is awaiting verification."));
  changed("events",d.events,()=>list("events",(d.events||[]).map(x=>row(human(x.step||x.event||x.state),[x.reason&&human(x.reason),x.verdict&&("Model: "+x.verdict),x.verified_worker_exit===true?("Worker exit verified"+(x.stop_to_verified_exit_ms!=null?" ("+x.stop_to_verified_exit_ms+" ms)":"")):"",(x.stamp?new Date(x.stamp/1000000).toLocaleTimeString():null),x.run].filter(Boolean).join(" · "),x.sequence||x.seq?badge("#"+(x.sequence||x.seq),"neutral"):null)),"No events have been recorded."));
  changed("settings",[p, v.busy],()=>{
    const rows=[row("Publisher identifier",p.source,p.mode==="sandbox"?badge("Sandbox"):null),
      row("Project processing","Disabling processing does not erase prior revisions.",button(p.enabled?"Disable":"Enable",()=>action("permissions",{enabled:!p.enabled},"Project permission updated.")))];
    for(const f of fields){
      const b=button(f.enabled?"Revoke write":"Authorize write",()=>action("permissions",{enabled:!f.enabled,field_id:fieldID(f)},"Field permission updated."));
      b.disabled=v.busy||p.paused;
      rows.push(row(f.label+" · "+human(f.field),(f.enabled?"The allowed write is limited to this field.":"No writes to this deadline.")+"\nField ID: "+fieldID(f),b,true));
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
    if(method==="POST"&&path==="/projects"&&out.project?.id){v.id=out.project.id;v.detail=null;v.keys={};setSection("overview");}
    if(dialog&&$(dialog).open)$(dialog).close();
    if(currentID===v.id||path==="/projects")say(success);
    v.epoch++;
    await refresh(true);
  }catch(e){say(e.message,true,errorID);}
  finally{if(submit)submit.disabled=false;v.busy=false;render();}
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
}
function openEdit(isNew=true) {
  if(v.busy||(isNew&&v.console.paused))return;
  const form=$("edit-form");
  form.reset();say("",false,"edit-error");
  $("create-options").hidden=!isNew;
  $("edit-title").textContent=isNew?"New project":"Edit project name";
  $("edit-description").textContent=isNew?"Give the agent a narrow, explicit scope.":"The enrolled publisher and field identities remain unchanged.";
  $("save").textContent=isNew?"Create project":"Save name";
  for(const child of $("create-options").querySelectorAll("input,select,button"))child.disabled=!isNew;
  if(isNew){$("field-inputs").replaceChildren();addField();updateMode();}
  else form.elements.name.value=project()?.name||"";
  $("edit").dataset.mode=isNew?"create":"edit";
  $("edit").showModal();
}
$("new-rail").addEventListener("click",()=>openEdit());
$("new-main").addEventListener("click",()=>openEdit());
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
