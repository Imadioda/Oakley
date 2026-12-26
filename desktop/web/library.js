"use strict";

const expandedFamilies=new Set();
let libraryOrder="activity", pinsOnly=false;

function resetLibrary(){
  searchText=stateFilter="";
  libraryOrder="activity";
  pinsOnly=false;
  expandedFamilies.clear()
}

function listTools(historyView){
  const states={"":"Tous les états",...(!historyView?{ready:"Sans analyse"}:{}),active:"En activité",
    completed:"Terminée",failed:"Échec",cancelled:"Annulée"};
  const orders=historyView?{activity:"Plus récentes",oldest:"Plus anciennes",name:"Nom A–Z"}:
    {activity:"Activité récente",created:"Création récente",name:"Nom A–Z"};
  const choices=(items,selected)=>Object.entries(items).map(([v,l])=>
    `<option value="${v}" ${selected===v?"selected":""}>${l}</option>`).join("");
  return `<div class="tools libraryTools">
    <h2>${historyView?"Exécutions":filter?"Expériences":"Bibliothèque"} <span class="count" id="count" aria-live="polite"></span></h2>
    <label class="searchBox">${sym("search")}<input type="search" id="query" placeholder="Rechercher…"
      aria-label="${historyView?"Rechercher une exécution":"Rechercher une expérience"}" value="${esc(searchText)}"></label>
    <label class="statusMenu">${sym("filter")}<select id="stateFilter" aria-label="Filtrer par état">${choices(states,stateFilter)}</select></label>
    <label class="statusMenu">${sym("sort")}<select id="libraryOrder" aria-label="Trier par">${choices(orders,libraryOrder)}</select></label>
    ${historyView?`<button id="refreshList" title="Actualiser" aria-label="Actualiser">${sym("reload")}</button>`:
      `<button id="pinsOnly" title="Épinglées uniquement" aria-label="Épinglées uniquement" aria-pressed="${pinsOnly}">${sym("pin")}</button>`}
  </div>`
}

function matchesState(status){
  return !stateFilter||(stateFilter==="active"?active(status):status===stateFilter)
}

function matchesQuery(item,run,query){
  const s=item.spec;
  return !query||fold([s.name,s.organism,s.project,sources[s.source],revisionLabel(item),
    run?modes[run.options.mode]:""].join(" ")).includes(query)
}

// Each row describes exactly one revision. Group after filtering so a previous
// name, project, or execution state can still lead to the relevant revision.
function families(studies,jobs,query){
  const latest=new Map(),groups=new Map();
  for(const job of jobs)if(!latest.has(job.study_id))latest.set(job.study_id,job);
  for(const item of studies){
    if((filter&&item.spec.project!==filter)||(pinsOnly&&!item.pinned))continue;
    const run=latest.get(item.id);
    if(!matchesState(run?.status||"ready")||!matchesQuery(item,run,query))continue;
    if(!groups.has(item.family))groups.set(item.family,[]);
    groups.get(item.family).push({item,run})
  }
  const activity=new Map();
  for(const rows of groups.values()){
    rows.sort((a,b)=>(b.item.revision||1)-(a.item.revision||1));
    const last=rows.reduce((time,{item,run})=>Math.max(time,item.created,run?.created||0),0);
    activity.set(rows,last)
  }
  return [...groups.values()].sort((a,b)=>{
    const x=a[0].item,y=b[0].item;
    if(x.pinned!==y.pinned)return x.pinned?-1:1;
    if(libraryOrder==="name")return x.spec.name.localeCompare(y.spec.name,"fr",{numeric:true});
    return libraryOrder==="created"?y.created-x.created:activity.get(b)-activity.get(a)
  })
}

function studyRow({item,run}){
  const s=item.spec;
  return `<button class="studyRow" data-study="${item.id}">
    <span class="studyName" title="${sources[s.source]}">${fileIcon(s.source)}<span><strong>${esc(s.name)}</strong>
      <small>${esc(s.organism)} · ${sources[s.source]} · ${revisionLabel(item)}</small></span></span>
    <span class="studyProject">${esc(s.project)}</span>
    <span class="studyRun">${run?`${modes[run.options.mode]}<small>${date(run.created)}</small>`:"Aucune"}</span>
    ${run?badge(run.status):'<span class="badge">Sans analyse</span>'}${sym("forward")}</button>`
}

function familyRows(rows){
  const {item}=rows[0],{family,pinned}=item;
  const open=expandedFamilies.has(family),name=esc(item.spec.name);
  const title=pinned?"Désépingler":"Épingler";
  return `<div class="studyGroup">
    <div class="studyLine">
      <button class="pinStudy" data-pin="${item.id}" aria-pressed="${pinned}" title="${title}" aria-label="${title} ${name}">${sym("pin")}</button>
      ${studyRow(rows[0])}
      ${rows.length>1?`<button class="versions" data-family="${family}" aria-expanded="${open}" aria-controls="versions-${family}"
        title="${open?"Masquer":"Afficher"} les versions précédentes" aria-label="${rows.length} versions de ${name}">
        ${sym("layers")}${rows.length}${sym("forward")}</button>`:""}
    </div>
    ${rows.length>1?`<div class="pastVersions" id="versions-${family}" ${open?"":"hidden"}>${rows.slice(1).map(studyRow).join("")}</div>`:""}
  </div>`
}

function historyRows(query){
  const items=new Map(home.studies.map(s=>[s.id,s]));
  const jobs=home.jobs.filter(j=>matchesState(j.status)&&matchesQuery(items.get(j.study_id),j,query));
  if(libraryOrder==="oldest")jobs.reverse();
  if(libraryOrder==="name")jobs.sort((a,b)=>items.get(a.study_id).spec.name.localeCompare(items.get(b.study_id).spec.name,"fr",{numeric:true}));
  $("#count").textContent=num(jobs.length);
  return jobs.length||!home.jobs.length?`<div class="panel">${jobTable(jobs)}</div>`:""
}

function libraryKey(historyView,project){
  return "library:"+(historyView?"history":project?"project:"+encodeURIComponent(project):"home")
}
function rememberLibrary(){
  const key=libraryKey(view==="history",filter);
  drafts.put(key,{searchText,stateFilter,libraryOrder,pinsOnly,expanded:[...expandedFamilies]})
}
function drawList(){
  const q=fold(searchText.trim()),historyView=view==="history";
  const list=$("#studyList");
  let content="";
  if(historyView)content=historyRows(q);
  else{
    const groups=families(home.studies,home.jobs,q);
    $("#count").textContent=num(groups.length);
    if($("#recent"))$("#recent").hidden=!!(q||stateFilter||pinsOnly);
    if($("#activity"))$("#activity").hidden=!!(q||(stateFilter&&stateFilter!=="active")||pinsOnly);
    if(groups.length)content=`<div class="studyLine listHead" aria-hidden="true">
      <div class="studyRow"><span>Expérience</span><span class="studyProject">Projet</span>
      <span class="studyRun">Dernière analyse</span><span>État</span></div></div>`+groups.map(familyRows).join("")
  }
  list.innerHTML=content||`<div class="quiet">${pinsOnly&&!q&&!stateFilter?"Aucune expérience épinglée.":"Aucun résultat pour ces critères."}
    <button class="flat" id="reset">Effacer les filtres</button></div>`;
  if($("#reset"))$("#reset").onclick=()=>{
    searchText=stateFilter="";pinsOnly=false;
    $("#query").value=$("#stateFilter").value="";
    $("#pinsOnly")?.setAttribute("aria-pressed","false");
    rememberLibrary();drawList();$("#query").focus()
  }
}

function activityStrip(jobs){
  const pending=jobs.filter(j=>active(j.status)).sort((a,b)=>Number(a.status==="queued")-Number(b.status==="queued")||a.created-b.created);
  if(!pending.length)return "";
  return `<section id="activity" aria-label="Analyses en activité">
    ${pending.slice(0,3).map(j=>{
      const item=byId(j.study_id);
      return `<button data-job="${j.id}">${badge(j.status)}<strong>${esc(item.spec.name)}</strong>
        <small>${revisionLabel(item)} · ${modes[j.options.mode]}</small><span>Suivre ${sym("forward")}</span></button>`
    }).join("")}
    ${pending.length>3?`<button data-nav="history">Voir tout l’historique</button>`:""}
  </section>`
}

async function changePin(button){
  const item=byId(button.dataset.pin),current=epoch;
  button.disabled=true;
  try{
    const result=await api(`/api/studies/${item.id}/pin`,{pinned:!item.pinned});
    if(current!==epoch)return;
    for(const entry of home.studies)if(entry.family===result.family)entry.pinned=result.pinned;
    drawList();
    ($(`[data-pin="${item.id}"]`)||$("#pinsOnly")).focus()
  }catch(e){
    if(current===epoch){button.disabled=false;toast(e.message)}
  }
}

function drawDashboard(historyView){
  if(!historyView){
    const inProject=new Set(home.studies.filter(s=>!filter||s.spec.project===filter).map(s=>s.id));
    const runs=home.jobs.filter(j=>inProject.has(j.study_id));
    const last=runs.find(j=>!active(j.status));
    $("#dashboard").innerHTML=activityStrip(runs)+(last?'<section id="recent" aria-label="Dernière analyse"></section>':"");
    preview(last)
  }
  drawList()
}

async function library(historyView=false,project="",restore=false){
  const version=epoch;
  const data=await api("/api/home");
  if(version!==epoch)return;
  home=data;
  const prior=drafts.get(libraryKey(historyView,project));
  if(!restore||prior){
    resetLibrary();
    if(prior){
      searchText=prior.searchText;stateFilter=prior.stateFilter;
      libraryOrder=prior.libraryOrder;pinsOnly=prior.pinsOnly;
      for(const id of prior.expanded)expandedFamilies.add(id)
    }
  }
  filter=project;origin=historyView?"history":"home";
  switchTo(origin,project||labels[origin]);
  if(!historyView&&!home.studies.length){
    page.innerHTML=`<p class="intro">Créez une expérience avec vos données ou choisissez un exemple.</p>${examples()}`;
    return
  }
  page.innerHTML=(historyView?"":'<div id="dashboard"></div>')+listTools(historyView)+
    `<section id="studyList" aria-label="${historyView?"Exécutions":"Expériences"}"></section>`;
  $("#query").oninput=e=>{searchText=e.target.value;rememberLibrary();drawList()};
  $("#stateFilter").onchange=e=>{stateFilter=e.target.value;rememberLibrary();drawList()};
  $("#libraryOrder").onchange=e=>{libraryOrder=e.target.value;rememberLibrary();drawList()};
  if(historyView)$("#refreshList").onclick=()=>library(true,"",true);
  else $("#pinsOnly").onclick=()=>{
    pinsOnly=!pinsOnly;rememberLibrary();
    $("#pinsOnly").setAttribute("aria-pressed",String(pinsOnly));
    drawList()
  };
  $("#studyList").onclick=e=>{
    const button=e.target.closest("[data-family],[data-pin]");
    if(!button)return;
    const {family}=button.dataset;
    if(!family)return changePin(button);
    const open=!expandedFamilies.has(family);
    if(open)expandedFamilies.add(family);
    else expandedFamilies.delete(family);
    rememberLibrary();
    button.setAttribute("aria-expanded",String(open));
    button.title=open?"Masquer les versions précédentes":"Afficher les versions précédentes";
    document.getElementById("versions-"+family).hidden=!open
  };
  drawDashboard(historyView);
  const mounted=epoch;
  async function poll(){
    if(epoch!==mounted)return;
    try{
      const next=await api("/api/home");
      if(epoch!==mounted)return;
      if(next.jobs.length!==home.jobs.length||next.jobs.some((j,i)=>j.id!==home.jobs[i]?.id||j.status!==home.jobs[i]?.status)){
        // A job transition must not replace the search field or change its selection.
        const pins=new Set(home.studies.filter(s=>s.pinned).map(s=>s.family));
        home=next;
        for(const item of home.studies)item.pinned=pins.has(item.family);
        $("#free").textContent=num(next.free)+" Gio disponibles";
        drawDashboard(historyView)
      }
      if(!home.jobs.some(j=>active(j.status)))return
    }catch(e){if(epoch===mounted)toast(e.message)}
    if(epoch===mounted)timer=setTimeout(poll,3500)
  }
  if(home.jobs.some(j=>active(j.status)))timer=setTimeout(poll,3500)
}
