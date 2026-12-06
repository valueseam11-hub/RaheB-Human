const $=id=>document.getElementById(id);
let representative=null;
let knowledge=[];
let task=null;
async function api(path,options={}){const response=await fetch(path,{...options,credentials:"same-origin",headers:{"Content-Type":"application/json",...(options.headers||{})}});const body=await response.json().catch(()=>({}));if(!response.ok){const detail=body.detail;const message=Array.isArray(detail)?detail.map(item=>item.msg||JSON.stringify(item)).join("; "):detail&&typeof detail==="object"?(detail.message||JSON.stringify(detail)):detail;throw new Error(message||"Request failed ("+response.status+")");}return body;}
function showError(target,error){$(target).innerHTML='<p class="error">'+escapeHtml(error.message)+'</p>';}
async function startDemo(){try{const session=await api("/api/demo/session",{method:"POST",body:"{}"});$("demo-status").textContent="Temporary synthetic-only session active · expires "+new Date(session.expires_at).toLocaleTimeString();return true;}catch(error){$("demo-status").textContent="Preview session unavailable: "+error.message;return false;}}const demoReady=startDemo();
const endDemoButton=$("end-demo");
if(endDemoButton)endDemoButton.disabled=true;
function renderRepresentative(){ $("rep-result").innerHTML=representative?"<strong>"+escapeHtml(representative.label)+"</strong><p>"+escapeHtml(representative.profession)+"</p><p>"+escapeHtml(representative.ai_disclosure)+"</p><b>State: "+escapeHtml(representative.state)+"</b><p>Draft only. No model, authority or external actions are enabled.</p>":'<p class="empty">No representative created yet.</p>'; }
async function hydrateWorkspace(){try{const [reps,sources,tasks]=await Promise.all([api("/api/representatives"),api("/api/knowledge"),api("/api/tasks")]);representative=reps[0]||null;renderRepresentative();knowledge=representative?sources.filter(item=>item.representative_id===representative.id):[];renderKnowledge();if(representative&&tasks.length){const saved=tasks.find(item=>item.representative_id===representative.id);if(saved){const draft=typeof saved.draft_json==="string"?JSON.parse(saved.draft_json):saved.draft_json;task={...saved,...draft,source_refs:saved.source_refs||[]};renderTask();}}}catch(error){showError("rep-result",error);}}
demoReady.then(ok=>{if(endDemoButton)endDemoButton.disabled=!ok;if(ok)hydrateWorkspace();});
$("end-demo")?.addEventListener("click",async()=>{
 if(!(await demoReady)){showError("demo-status",new Error("Synthetic preview session is unavailable. Refresh the page to retry."));return;}
 if(!window.confirm("End this preview and permanently delete its temporary synthetic records?"))return;
 const button=$("end-demo");
 if(button)button.disabled=true;
 try{
  await api("/api/demo/session",{method:"DELETE",body:"{}"});
  representative=null;knowledge=[];task=null;
  renderRepresentative();renderKnowledge();
  $("task-result").innerHTML='<p class="empty">Preview ended. Temporary synthetic records were deleted.</p>';
  $("demo-status").textContent="Preview ended. Start a new preview by refreshing this page.";
  ["create-rep","add-knowledge","submit-task","end-demo"].forEach(id=>{const control=$(id);if(control)control.disabled=true;});
 }catch(error){
  showError("demo-status",error);
  if(button)button.disabled=false;
 }
});
$("create-rep").addEventListener("click",async()=>{try{if(!(await demoReady))throw new Error("Synthetic preview session is unavailable. Refresh the page to retry.");const result=await api("/api/representatives",{method:"POST",body:JSON.stringify({label:$("repname").value.trim()||"My Professional Representative",profession:$("profession").value})});representative=result;renderRepresentative();}catch(error){showError("rep-result",error);}});
$("add-knowledge").addEventListener("click",async()=>{if(!representative){$("knowledge-list").textContent="Create your preview representative first.";return;}try{if(!(await demoReady))throw new Error("Synthetic preview session is unavailable. Refresh the page to retry.");const customTitle=$("custom-source-title").value.trim(),customContent=$("custom-source-content").value.trim();if(Boolean(customTitle)!==Boolean(customContent))throw new Error("For a custom source, enter both its title and content, or leave both blank to use a built-in fixture.");const payload={representative_id:representative.id};if(customTitle){payload.title=customTitle;payload.content=customContent;}else{payload.fixture_id=$("sample-knowledge").value;}const result=await api("/api/knowledge",{method:"POST",body:JSON.stringify(payload)});knowledge.push(result);renderKnowledge();}catch(error){showError("knowledge-list",error);}});
function renderKnowledge(){$("knowledge-list").innerHTML=knowledge.length?knowledge.map(k=>'<div class="record"><b>'+escapeHtml(k.title)+'</b><span class="state"> '+escapeHtml(k.state)+'</span><p>'+escapeHtml(k.content||"Synthetic source content is retained in this owner-scoped workspace.")+'</p><small>Source: '+escapeHtml(k.data_scope)+' · SHA-256: '+escapeHtml((k.content_digest||"").slice(0,16))+'… · Version '+escapeHtml(k.version)+'</small><br><button class="btn secondary" data-approve="'+escapeHtml(k.id)+'" '+(k.state==="APPROVED"?"disabled":"")+'>Owner approve</button></div>').join(""):'<p class="empty">No sources added.</p>';document.querySelectorAll("[data-approve]").forEach(button=>button.addEventListener("click",async()=>{try{const result=await api("/api/knowledge/"+encodeURIComponent(button.dataset.approve)+"/approve",{method:"POST",body:"{}"});const item=knowledge.find(k=>k.id===result.id);item.state=result.state;renderKnowledge();}catch(error){showError("knowledge-list",error);}}));}
$("submit-task").addEventListener("click",async()=>{if(!representative){$("task-result").textContent="Create a preview representative first.";return;}const taskTypes={reconciliation:"reconciliation_checklist",report:"management_report_outline",controls:"control_summary"};try{if(!(await demoReady))throw new Error("Synthetic preview session is unavailable. Refresh the page to retry.");task=await api("/api/tasks",{method:"POST",body:JSON.stringify({representative_id:representative.id,task_type:taskTypes[$("task-type").value],request_text:"Prepare a synthetic professional work draft for human review."})});renderTask();}catch(error){showError("task-result",error);}});
function renderTask(){const refs=task.source_refs||[];$("task-result").innerHTML='<span class="state">'+escapeHtml(task.state)+'</span><h3>'+escapeHtml(task.title)+'</h3><ul>'+task.bullets.map(item=>"<li>"+escapeHtml(item)+"</li>").join("")+'</ul><b>Approved source records</b>'+(refs.length?'<ul>'+refs.map(source=>'<li>'+escapeHtml(source.title)+' · v'+escapeHtml(source.version)+' · '+escapeHtml(source.content_digest.slice(0,16))+'…</li>').join("")+'</ul>':'<p>'+((task.source_ids||[]).length)+' source(s) linked</p>')+'<p>'+escapeHtml(task.generated_by||"deterministic_synthetic_demo")+'</p><p>Deterministic synthetic draft. No AI model or external action was invoked.</p>'+ (task.state==="AWAITING_HUMAN_REVIEW"?'<div class="review-actions"><button class="btn primary" id="review-approve">Approve this draft</button><button class="btn secondary" id="review-reject">Reject draft</button></div>':'<p>This draft has already been reviewed.</p>');if(task.state==="AWAITING_HUMAN_REVIEW"){$("review-approve").addEventListener("click",()=>review("approve_draft"));$("review-reject").addEventListener("click",()=>review("reject_draft"));}}
async function review(decision){try{const result=await api("/api/tasks/"+encodeURIComponent(task.id)+"/review",{method:"POST",body:JSON.stringify({decision,note:"Reviewed in synthetic demonstration workspace."})});$("task-result").innerHTML='<p class="review-state">'+(decision==="approve_draft"?"✓ Human reviewed and approved this draft.":"Draft rejected by human reviewer.")+'</p><p>Recorded server-side as '+escapeHtml(result.state)+'. No external action took place.</p>';}catch(error){showError("task-result",error);}}
function escapeHtml(value){return String(value).replace(/[&<>"']/g,char=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));}
const careerFields=["career-current","career-target","career-story","career-requirements","career-evidence"];
function careerMap(){
 const current=$(careerFields[0]).value.trim(),target=$(careerFields[1]).value.trim(),story=$(careerFields[2]).value.trim();
 const requirements=$(careerFields[3]).value.split(String.fromCharCode(10)).map(x=>x.trim()).filter(Boolean);
 const evidence=$(careerFields[4]).value.split(String.fromCharCode(10)).map(x=>x.trim()).filter(Boolean);
 const out=$("career-output");
 if(!current&&!target&&!story&&!requirements.length&&!evidence.length){out.innerHTML='<p class="error">Add at least one career detail or requirement to build a map.</p>';return;}
 const rows=requirements.map((req,i)=>({req,evidence:evidence[i]||""}));
 out.innerHTML='<div class="career-result-head"><span class="state">OWNER-DIRECTED PREPARATION</span><h3>'+escapeHtml(current||"Current role not specified")+' → '+escapeHtml(target||"Career direction not specified")+'</h3></div>'+
 (story?'<p><b>Your professional narrative</b><br>'+escapeHtml(story)+'</p>':'')+
 (rows.length?'<h4>Requirement-by-requirement evidence map <small>(paired by line order; not relevance-verified)</small></h4><div class="career-map-rows">'+rows.map(row=>'<article><b>'+escapeHtml(row.req)+'</b><span class="state">'+(row.evidence?'USER-ENTERED EVIDENCE':'NOT YET EVIDENCED')+'</span><p>'+(row.evidence?escapeHtml(row.evidence):'No evidence entered for this requirement. This is not a finding that you lack the skill.')+'</p></article>').join('')+'</div>':'<p>Add role requirements to compare them with evidence you can substantiate.</p>')+
 '<p class="career-result-note">This is a private, in-browser working note. It has not been independently verified, saved, sent to an employer or assessed for hiring suitability. Review each claim and add dates, outcomes and source references before using it professionally.</p>';
}
$("career-map")?.addEventListener("click",careerMap);


const workflowFields=["wf-baseline","wf-ai","wf-review","wf-correction","wf-exception","wf-coordination","wf-training","wf-cases"];
function calculateWorkflowImpact(){
 const values=workflowFields.map(id=>Number($(id).value));
 const out=$("wf-output");
 if(values.some((v,i)=>!Number.isFinite(v)||v<0||(i===7&&v<1)||v>1000000||(i===7&&!Number.isInteger(v)))){
  out.innerHTML='<p class="error">Enter valid non-negative minutes and a positive whole number of completed cases.</p>';return;
 }
 const [baseline,ai,review,correction,exception,coordination,training,cases]=values;
 const total=ai+review+correction+exception+coordination+training;
 const saved=baseline-total;
 const perCase=total/cases;
 const needsReview=saved<=0;
 out.innerHTML='<span class="state">WORKFLOW-LEVEL ESTIMATE · NOT AN EMPLOYEE SCORE</span><h3>'+ (saved>0?escapeHtml(String(saved))+' net human minutes saved':saved<0?escapeHtml(String(Math.abs(saved)))+' additional human minutes required':'No net human time saved')+'</h3>'+
 '<div class="career-map-rows"><article><b>Baseline human effort</b><p>'+baseline+' min</p></article><article><b>Total assisted-work human effort</b><p>'+total+' min</p></article><article><b>Human effort per case</b><p>'+perCase.toFixed(1)+' min</p></article><article><b>Completed cases</b><p>'+cases+'</p></article></div>'+
 '<p>Included AI preparation, review, correction/rework, exception handling, coordination and training/practice time. Net result = baseline minus all assisted-work human effort.</p>'+
 (needsReview?'<p class="wf-warning">Workflow review required: there is no positive net human time saving. Investigate quality, unresolved exceptions, customer outcomes and whether the process should be redesigned.</p>':'<p class="wf-note">A positive time estimate is not proof of improved quality, safe deployment or a business case. Validate quality, errors, customer outcomes and the full operating cost.</p>')+
 '<p class="career-result-note">This estimate describes the workflow only. It does not establish that any employee or role is replaceable.</p>';
}
$("wf-calculate")?.addEventListener("click",calculateWorkflowImpact);
