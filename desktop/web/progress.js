"use strict";

// Monitor the queue independently of the current experiment and the library timer.
const monitor=(()=>{
  const watched=new Map(),button=$("#liveActivity"),notice=$("#jobNotice");
  let next,busy=false,dismiss;
  function paint(){
    const entries=[...watched],first=entries.find(([,s])=>s==="running")||entries[0];
    button.hidden=!first;
    if(!first){delete button.dataset.job;return}
    const [id,state]=first;
    button.dataset.job=id;
    button.title="Suivre l’analyse";
    button.innerHTML=sym("chart")+`<span>${state==="queued"?"En attente":state==="running"?"Analyse en cours":"Arrêt demandé"}</span>${entries.length>1?" · "+entries.length:""}`;
    button.setAttribute("aria-label","Suivre l’analyse · "+statusNames[state])
  }
  function notify(id,state){
    const run=home?.jobs.find(j=>j.id===id);
    const label=run?byId(run.study_id)?.spec.name:"";
    notice.innerHTML=`<div><strong>${state==="completed"?"Analyse terminée":state==="failed"?"Échec de l’analyse":"Analyse annulée"}</strong>
      ${label?`<small>${esc(label)}</small>`:""}</div>
      <button data-job="${esc(id)}">${state==="completed"?"Voir les résultats":"Voir le suivi"}</button>
      <button class="flat" aria-label="Fermer">${sym("close")}</button>`;
    notice.hidden=false;
    notice.onclick=e=>{if(e.target.closest("button"))notice.hidden=true};
    clearTimeout(dismiss);dismiss=setTimeout(()=>notice.hidden=true,12000)
  }
  function track(id,state="queued"){
    watched.set(id,state);paint();schedule()
  }
  function schedule(){
    if(watched.size&&!busy&&!next)next=setTimeout(poll,2900)
  }
  async function poll(){
    next=null;busy=true;
    const ids=[...watched.keys()],params=new URLSearchParams();
    for(const id of ids)params.append("watch",id);
    try{
      const data=await api("/api/activity?"+params);
      for(const row of data){
        if(active(row.status))watched.set(row.id,row.status);
        else if(watched.delete(row.id))notify(row.id,row.status)
      }
      paint()
    }catch{button.title="Suivi momentanément indisponible. Nouvelle tentative automatique."}
    finally{busy=false;schedule()}
  }
  function start(){
    for(const j of home.jobs)if(active(j.status))track(j.id,j.status)
  }
  return {start,track}
})();

const stageLabels={completed:"Terminée",running:"En cours",submitted:"Soumise",waiting:"En attente",
  stopped:"Interrompue",partial:"En partie",skipped:"Non exécutée",failed:"Échec",unknown:"Non documentée"};
function elapsed(seconds){
  if(seconds==null)return "—";
  const n=Math.max(0,Math.floor(seconds)),min=Math.floor(n/60),pad=v=>String(v).padStart(2,"0");
  return (min>=60?Math.floor(min/60)+" h ":"")+pad(min%60)+" min "+pad(n%60)+" s"
}
function stageLine(row){
  const symbol={completed:"✓",running:"",submitted:"",failed:"!",stopped:"−",partial:"·"};
  const count=row.total?`${num(row.done)} / ${num(row.total)} ${row.unit}${row.total>1?"s":""}`:"";
  const detail=[count,row.sample?"Échantillon "+row.sample:""].filter(Boolean).join(" · ");
  return `<li class="runStage is-${row.state}" data-stage="${esc(row.id)}">
    <span class="runNode" aria-hidden="true">${symbol[row.state]||""}</span>
    <div><strong>${esc(row.title)}</strong>${detail?`<small>${esc(detail)}</small>`:""}
      ${row.total>1?`<progress value="${row.done}" max="${row.total}" aria-label="${esc(count)}"></progress>`:""}</div>
    <span class="stageState">${stageLabels[row.state]}</span></li>`
}
function machinePanel(r){
  if(!r)return "";
  const gib=n=>num(Math.round(n/2**30*10)/10)+" Gio";
  const meter=(key,label)=>`<div class="hostMeter"><div class="row spread"><span>${label}</span>
    <strong>${r[key]==null?"Indisponible":num(r[key])+" %"}</strong></div>
    ${r[key]!=null?`<progress max="100" value="${r[key]}" aria-label="${label}"></progress>`:""}</div>`;
  return `<section class="machinePanel"><h3>Ressources du Mac</h3><small>Toutes les applications du poste</small>
    ${meter("cpu","Processeur")}${meter("ram","Mémoire utilisée")}
    ${r.available!=null?`<small>${gib(r.available)} disponibles sur ${gib(r.total)}</small>`:""}
    <div class="row spread diskSpace"><span>Disque libre</span><strong>${r.free!=null?gib(r.free):"Indisponible"}</strong></div>
    ${r.alerts.map(s=>note(s,"warn")).join("")}</section>`
}
function hostHistory(rows){
  if(!rows?.length)return "";
  const first=rows[0][0],last=rows[rows.length-1][0],duration=Math.max(1,last-first);
  const line=(i,color)=>`<polyline fill="none" stroke="${color}" stroke-width="1.8" points="${rows.map(r=>((r[0]-first)*260/duration)+","+(100-r[i])).join(" ")}"/>`;
  return `<div class="followInfo"><h3>Historique de la machine</h3>
    <p>${num(rows.length)} relevés · ${elapsed(last-first)} · toutes applications</p>
    ${rows.length>1?`<svg viewBox="0 0 260 100" aria-label="CPU et mémoire de 0 à 100 %">
    <path d="M0 50h260 M0 99h260" stroke="#d7dfee"/>${line(1,"#4948ca")}${line(2,"#00866a")}</svg>`:""}
    <p>Maximum <strong style="color:#4948ca">CPU ${num(Math.max(...rows.map(r=>r[1])))} %</strong> · <strong style="color:#00866a">RAM ${num(Math.max(...rows.map(r=>r[2])))} %</strong></p>
    <small>Minimum libre sur disque · ${(Math.min(...rows.map(r=>r[3]))/2**30).toFixed(2)} Gio</small></div>`
}
function progressPanel(d){
  const p=d.progress,busy=active(d.state),duration=p.elapsed??p.queued;
  const title={running:"Analyse en cours",queued:"En attente du moteur",cancelling:"Arrêt demandé",
    cancelled:"Analyse annulée",failed:"Échec de l’analyse",completed:"Analyse terminée"}[d.state];
  const problem=p.rows.find(row=>row.state==="failed");
  const hint=problem?[problem.title,problem.sample].filter(Boolean).join(" · "):"";
  const submitted=p.rows.some(row=>row.state==="submitted");
  const current=p.rows.find(row=>row.state==="running")||p.rows.find(row=>row.state==="submitted");
  return `<div class="progressLayout">
    <section class="runTimeline"><div class="row spread runHeading">
      ${current&&d.state==="running"?`<button class="flat" id="jumpStage" data-stage="${esc(current.id)}" title="Aller à l’étape">
        ${esc(current.title)}${current.total?` · ${num(current.done)}/${num(current.total)}`:""}${sym("forward")}</button>`:`<h2>${title}</h2>`}
      ${duration!=null?`<span title="${p.elapsed!=null?"Durée hors attente":"Temps en file"}">${elapsed(duration)}</span>`:""}</div>
      ${p.advice?`<div class="note error">${hint?`<strong>${esc(hint)}</strong><br>`:""}${esc(p.advice)}</div>`:""}
      <ol>${p.rows.map(stageLine).join("")}</ol>
    </section>
    <aside>${machinePanel(p.resources)}${hostHistory(p.history)}
      ${p.warnings.length?`<details class="note warn runWarnings" open><summary>${num(p.warnings.length)} avertissement(s)</summary><ul>${p.warnings.map(x=>`<li>${esc(x)}</li>`).join("")}</ul></details>`:""}
      <div class="followInfo"><h3>Suivi de l’exécution</h3>
      ${busy?`<p>Vous pouvez fermer Oakley et retrouver le calcul dans l’historique.</p>`:""}
      ${submitted?"<p>Une tâche soumise attend sa confirmation de fin dans Nextflow.</p>":""}
      ${!busy&&p.elapsed==null?"<p>Durée de calcul indisponible pour cette exécution.</p>":""}
      <button class="flat" data-tab="logs">${sym("document")}Consulter le journal</button>
      ${d.state==="completed"?'<button class="primary" data-tab="summary">Voir les résultats</button>':""}</div>
    </aside></div>`
}
function logPanel(d){
  return `<div class="row spread"><h2>Journal technique</h2><small>Derniers 12 ko par journal</small></div>
    <pre tabindex="0">${esc(d.log||"Aucun message.")}</pre>
    <div class="row logFiles">${d.logs.map(name=>dl(name,name)).join("")}</div>
    <small class="break">${esc(d.path)}</small>
    <div class="traceRows" data-size="${d.steps.length}">${traceTable(d)}</div>`
}

function traceTable(d){
  return d.steps.length?`<div class="panel section"><h3>Tâches Nextflow</h3>${table(["Tâche","État","Durée"],[...d.steps].reverse().map(t=>tr([t.name,t.status,t.duration].map(esc))).join(""))}</div>`:""
}
