"use strict";
const $=s=>document.querySelector(s), page=$("#page");
const token=location.hash.slice(1);
history.replaceState(null,"","/");
const bridge=window.webkit?.messageHandlers?.oakley;
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const active=s=>["queued","running","cancelling"].includes(s);
const modes={de:"Expression différentielle",explore:"Exploration",counts:"Comptage",align:"Alignement",qc:"Contrôle qualité"};
const statusNames={completed:"Terminée",failed:"Échec",running:"En cours",queued:"En attente",cancelled:"Annulée",cancelling:"Annulation"};
const badge=s=>`<span class="badge ${s||''}">${statusNames[s]||"Prête"}</span>`;
const num=x=>Number(x).toLocaleString("fr-FR");
const date=t=>new Date(t*1000).toLocaleString("fr-FR",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"});
const stat=(k,v)=>`<div class="stat"><small>${esc(k)}</small><strong>${esc(v)}</strong></div>`;
const note=(s,cls="")=>`<div class="note break ${cls}">${esc(s)}</div>`;
const table=(cols,rows)=>`<div class="scroll"><table><thead><tr>${cols.map(c=>`<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
const tr=(a,attr="")=>`<tr ${attr}>${a.map(v=>`<td>${v}</td>`).join("")}</tr>`;
const icon=(d)=>`<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
const download=icon("M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4");
let home,view="",selected,tab,filter="",job,detail,contrast=1,offset=0,timer,banner,epoch=0;
function toast(message){
  const t=$("#toast"); t.textContent=message;t.hidden=false;
  clearTimeout(banner);banner=setTimeout(()=>t.hidden=true,6500)
}
async function api(url,data,binary=false){
  let r=await fetch(url,{headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},method:data?"POST":"GET",body:data?JSON.stringify(data):undefined});
  if(!r.ok){let msg=await r.json().catch(()=>({})); throw Error(Array.isArray(msg.detail)?msg.detail.map(x=>x.loc.slice(1).join(" / ")+" · "+x.msg).join("\n"):(msg.detail||"Le service local ne répond pas."))}
  return binary?r.blob():r.json()
}
const byId=id=>home.studies.find(s=>s.id===id);
const jobsFor=id=>home.jobs.filter(r=>r.study_id===id);
const fileUrl=(id,name)=>`/api/jobs/${id}/file?name=${encodeURIComponent(name)}`;
const dl=(name,title="")=>`<button data-save="${esc(name)}" class="${title?'primary':'flat'}" title="Enregistrer ${esc(name)}">${download} ${esc(title)}</button>`;
async function save(name, url=fileUrl(job.id,name)){
  if(bridge){let saved=await bridge.postMessage({action:"save",url,name});if(saved) toast("Fichier enregistré dans "+saved)}
  else{let a=document.createElement("a");a.href=URL.createObjectURL(await api(url,null,true));a.download=name.split("/").pop();a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)}
}

const glyph={
  home:"M9 3h6m-5 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M7 14h10",
  history:"M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v5l3 2",
  resources:"M3 5a9 3 0 1 0 18 0 9 3 0 1 0-18 0v14a9 3 0 0 0 18 0V5M3 12a9 3 0 0 0 18 0",
  examples:"M3 5q5-2 9 1 4-3 9-1v15q-5-2-9 1-4-3-9-1zM12 6v15",
  help:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9a3 3 0 1 1 4 3q-1 .4-1 2m0 3v.1",
  folder:"M3 6q0-2 2-2h5l2 3h7q2 0 2 2v9q0 2-2 2H5q-2 0-2-2z",
  search:"M16 16l5 5M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0",
  back:"M20 12H4m7-7-7 7 7 7",forward:"M9 6l6 6-6 6",
  plus:"M12 5v14M5 12h14",reload:"M3 10a9 9 0 1 1 1 7M3 4v6h6",
  matrix:"M3 5h18v14H3zM3 10h18M3 15h18M9 5v14M15 5v14",
  fastq:"M4 5h7m3 0h6M4 10h3m3 0h8M6 15h8m3 0h3M4 20h5m3 0h7",
  bam:"M3 6h13M3 12h18M3 18h10M7 4v4m4 2v4m-3 2v4",
  filter:"M3 8h4m4 0h10M3 16h10m4 0h4M11 8a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 16a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  open:"M6 18 18 6M6 6h12v12",run:"M6 4v16l13-8z",
  copy:"M9 9h12v12H9zM5 15H3V3h12v2",
  chart:"M4 3v17h17M8 16v-5m5 5V6m5 10V9"
};
const sym=k=>icon(glyph[k]);
const sources={fastq:"FASTQ",matrix:"Comptages",bam:"BAM"};
const fileIcon=key=>`<span class="sourceIcon ${key}" aria-hidden="true">${sym(key)}</span>`;
const labels={home:"Expériences",history:"Historique",resources:"Ressources",examples:"Exemples",help:"Aide et raccourcis"};
const projects=()=>[...new Set(home.studies.map(s=>s.spec.project))];
const fold=x=>x.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
let searchText="",stateFilter="",origin="home",previousStudy,previewCache;
$("#new").insertAdjacentHTML("afterbegin",sym("plus"));
$("#help").insertAdjacentHTML("afterbegin",sym("help"));
$("#back").innerHTML=sym("back");
function menu(open){
  document.body.classList.toggle("menuOpen",open);
  $("#menu").setAttribute("aria-expanded",String(open))
}
$("#menu").onclick=()=>menu(!document.body.classList.contains("menuOpen"));
function switchTo(v,label){
  clearTimeout(timer);page.onclick=null;view=v;epoch++;menu(false);
  page.setAttribute("aria-busy","false");
  $("h1").textContent=label;
  $("h1").focus({preventScroll:true});
  $("#new").hidden=["job","study","form"].includes(v);
  $("#back").hidden=!$("#new").hidden;
  $("#back").title=v==="job"?"Revenir à l’expérience":v==="form"&&previousStudy?"Revenir à l’expérience":labels[origin];
  $("#back").setAttribute("aria-label",$("#back").title);
  window.scrollTo(0,0);
  const navKey=labels[v]?v:origin;
  $("#nav").innerHTML=["home","history","resources","examples"].map(k=>`<button data-nav="${k}" ${k===navKey&&!(k==="home"&&filter)?'aria-current="page"':""}>${sym(k)}${labels[k]}</button>`).join("");
  $("#help").setAttribute("aria-current",String(v==="help"));
  $(".projectLabel").hidden=!home.studies.length;
  $("#projects").innerHTML=projects().map(p=>`<button ${filter===p&&navKey==="home"?'aria-current="page"':""} data-project="${esc(p)}">${sym("folder")}<span>${esc(p)}</span></button>`).join("");
  $("#free").textContent=num(home.free)+" Gio disponibles";
}
function jobTable(jobs){
  if(!jobs.length)return '<p class="quiet">Aucune exécution pour le moment.</p>';
  return table(["Expérience","Analyse","Lancement","État",""],jobs.map(j=>tr([
    esc(byId(j.study_id).spec.name),modes[j.options.mode],date(j.created),badge(j.status),sym("forward")],`data-job="${j.id}" tabindex="0"`)).join(""))
}
function previewLink(j){
  return `<button data-job="${j.id}" class="previewAction">${active(j.status)?"Suivre le calcul":j.status==="completed"?"Voir les résultats":"Ouvrir le journal"}${sym("open")}</button>`
}
// Leave the original SVG file and plotted coordinates intact. Wide y ticks need extra room.
function fitScatter(svg){
  if(!svg.includes("translate(14 160)"))return svg;
  return svg.replace('viewBox="0 0 760 350"','viewBox="-56 0 816 350"')
    .replace('width="760"','width="816"').replace("translate(14 160)","translate(-36 160)")
}
async function preview(j){
  const target=$("#recent");
  if(!target||!j)return;
  const s=byId(j.study_id).spec;
  const simple=`<div class="recentLine">Dernière analyse ${badge(j.status)}</div>
    <h2>${esc(s.name)}</h2>`;
  target.innerHTML=`<div>${simple}<p>${modes[j.options.mode]} · ${date(j.created)}</p>${previewLink(j)}</div>`;
  if(j.status!=="completed")return;
  try{
    if(previewCache?.id!==j.id){
      const res=await api("/api/jobs/"+j.id);
      if(!target.isConnected)return;
      const c=res.stats?.contrasts[0];
      const key=c?"volcano-1":"pca";
      if(!res.files.some(f=>f.name===`results/${key}.svg`))return;
      const blob=await api(fileUrl(j.id,`results/${key}.svg`),null,true);
      // Reuse the exported coordinates. Only the preview palette and label sizes change.
      const svg=fitScatter(await blob.text()).replace("background:white;font:12px sans-serif;fill:#253958","background:none;font:17px sans-serif;fill:#cdd8f6")
        .replaceAll("#e5eaef","#42547b").replaceAll("#a5b5c4","#b5bfd5")
        .replaceAll("#2855aa","#79c6ff").replaceAll("#ce5349","#ffa38f")
        .replaceAll('r="2.8"','r="3.9"');
      previewCache={id:j.id,c,svg};
    }
    if(!target.isConnected)return;
    const {c,svg}=previewCache;
    const url=URL.createObjectURL(new Blob([svg],{type:"image/svg+xml"}));
    target.innerHTML=`<div>${simple}${c?`<p>${esc(c.label)} · p ajustée &lt; ${num(j.options.alpha)}</p>
      <div class="directions"><span class="up">${num(c.up)} en hausse</span><span class="down">${num(c.down)} en baisse</span></div>`:`<p>${modes[j.options.mode]} · ${date(j.created)}</p>`}
      ${previewLink(j)}</div>
      <button class="previewPlot" data-job="${j.id}" data-plot title="Ouvrir les figures"><img alt="${c?"Volcano plot du premier contraste":"Analyse en composantes principales"}"></button>`;
    const img=target.querySelector("img");
    img.onload=img.onerror=()=>URL.revokeObjectURL(url);
    img.src=url
  }catch(e){if(target.isConnected)toast("Aperçu indisponible. "+e.message)}
}
function drawList(){
  const q=fold(searchText);
  const studies=home.studies.filter(({id,spec:s})=>{
    const status=jobsFor(id)[0]?.status||"ready";
    return (!filter||s.project===filter)&&(!stateFilter||(stateFilter==="active"?active(status):status===stateFilter))
      &&fold([s.name,s.organism,s.project,sources[s.source]].join(" ")).includes(q)
  });
  $("#count").textContent=studies.length;
  $("#studyList").innerHTML=studies.length?`<div class="listHead studyRow"><span>Expérience</span><span>Projet</span><span>Entrée</span><span>Dernière analyse</span><span>État</span></div>`+studies.map(({id,spec:s})=>{
    const j=jobsFor(id)[0];
    return `<button class="studyRow" data-study="${id}">
      <span class="studyName">${fileIcon(s.source)}<span><strong>${esc(s.name)}</strong><small>${esc(s.organism)}</small></span></span>
      <span>${esc(s.project)}</span><span>${sources[s.source]}</span>
      <span>${j?date(j.created):"Aucune"}</span>${badge(j?.status)}${sym("forward")}</button>`
  }).join(""):`<div class="quiet">Aucune expérience ne correspond à ces critères.<button class="flat" id="reset">Effacer les filtres</button></div>`;
  if($("#reset"))$("#reset").onclick=()=>{searchText=stateFilter="";$("#query").value=$("#stateFilter").value="";drawList()};
}
function examples(){
  return `<div class="panel examples"><h2>Simulation RNA-seq</h2><p>Partez des FASTQ de six échantillons fictifs pour tester le parcours complet, du contrôle qualité au rapport.</p>
    <button data-demo="sim">${fileIcon("fastq")}Simulation FASTQ</button>
    <hr><h2>Plan factoriel simulé</h2><p>Comparez les groupes au sein d’un tissu avec 24 échantillons fictifs. Essayez limma-voom, les modules WGCNA, l’utilisation des exons et GSEA.</p>
    <button data-demo="extended">${fileIcon("matrix")}Plan factoriel</button>
    ${home.public?`<hr><h2>Expression différentielle chez la drosophile</h2><p>Explorez les comptages publics de pasilla et comparez les sept échantillons des groupes treated et untreated.</p><button data-demo="public">${fileIcon("matrix")}Matrice pasilla</button>`:""}</div>`
}
function showInfo(k){
  origin=k;switchTo(k,labels[k]);
  page.innerHTML=k==="examples"?`<p class="intro">Chaque exemple préremplit une nouvelle expérience. Vous pourrez ajuster les paramètres avant de lancer le calcul.</p>${examples()}`:
    `<div class="panel help"><h2>Démarrer une analyse</h2>
    <p>Choisissez <b>Nouvelle expérience</b> pour utiliser vos données ou ouvrez les <button class="flat" data-nav="examples">Exemples</button> pour essayer un jeu fourni.</p>
    <p>Vérifiez les échantillons puis choisissez les groupes à comparer. Créez l’expérience et sélectionnez l’étape à atteindre. L’analyse démarre uniquement avec <b>Lancer l’analyse</b>.</p>
    <h2>Retrouver les résultats</h2><p>Dans <button class="flat" data-nav="history">Historique</button> ouvrez une exécution pour suivre sa progression, lire son journal ou télécharger un fichier. Le rapport HTML peut être imprimé en PDF depuis le navigateur.</p>
    <h2>Raccourcis</h2><p><kbd>⌘ F</kbd> Rechercher dans la liste affichée</p><p><kbd>⌘ N</kbd> Créer une expérience</p><p><kbd>Échap</kbd> Fermer le menu ou effacer une recherche</p>
    <h2>Stockage local</h2><p>Gardez les données importées à leur emplacement. Les résultats sont enregistrés dans le dossier suivant.</p><code class="break">${esc(home.location)}</code></div>`
}
async function library(historyView=false,project="",restore=false){
  const version=epoch;
  const data=await api("/api/home");
  if(version!==epoch)return;
  home=data;
  if(!restore)searchText=stateFilter="";
  filter=project;origin=historyView?"history":"home";
  switchTo(origin,project||labels[origin]);
  if(historyView){
    page.innerHTML=`<div class="row spread tools"><h2>Exécutions <span class="count">${home.jobs.length}</span></h2><button data-nav="history">${sym("reload")}Actualiser</button></div><div class="panel">${jobTable(home.jobs)}</div>`
  }else if(!home.studies.length){
    page.innerHTML=`<p class="intro">Créez une expérience avec vos données ou choisissez un exemple.</p>${examples()}`
  }else{
    const j=home.jobs.find(j=>!filter||byId(j.study_id).spec.project===filter);
    page.innerHTML=`${j?'<section id="recent" aria-label="Dernière analyse"></section>':""}
      <div class="tools libraryTools"><h2>${filter?"Expériences":"Bibliothèque"} <span class="count" id="count"></span></h2>
      <label class="searchBox">${sym("search")}<input type="search" id="query" placeholder="Rechercher…" aria-label="Rechercher une expérience" value="${esc(searchText)}"></label>
      <label class="statusMenu">${sym("filter")}<select id="stateFilter" aria-label="Filtrer par état">
      ${Object.entries({"":"Tous les états",ready:"Prête",active:"En activité",completed:"Terminée",failed:"Échec",cancelled:"Annulée"}).map(([v,l])=>`<option value="${v}" ${v===stateFilter?"selected":""}>${l}</option>`).join("")}</select></label></div>
      <section id="studyList" aria-label="Expériences"></section>`;
    $("#query").oninput=e=>{searchText=e.target.value;drawList()};
    $("#stateFilter").onchange=e=>{stateFilter=e.target.value;drawList()};
    drawList();preview(j)
  }
  if(home.jobs.some(j=>active(j.status)))timer=setTimeout(pollList,3500);
  async function pollList(){
    const version=epoch;
    const next=await api("/api/home");
    if(version!==epoch)return;
    if(next.jobs.some((j,i)=>j.id!==home.jobs[i]?.id||j.status!==home.jobs[i]?.status)){
      const focus=document.activeElement.id,top=window.scrollY;
      await library(historyView,project,true);
      if(view!==origin)return;
      if(focus==="query"||focus==="stateFilter")$("#"+focus)?.focus({preventScroll:true});
      window.scrollTo(0,top)
    }else if(next.jobs.some(j=>active(j.status)))timer=setTimeout(pollList,3500)
  }
}

const input=(id,label,v="",extra="")=>`<label class="${id==="provenance"?"wide":""}"><span>${esc(label)}</span><input id="${id}" value="${esc(v)}" ${extra}></label>`;
const pick=(id,label,v="",folder=false)=>`<div class="wide"><label for="${id}">${esc(label)}</label><div class="pick"><input id="${id}" placeholder="Chemin local…" value="${esc(v)}"><button type="button" data-pick="${id}" data-folder="${folder?'yes':'no'}" aria-label="Parcourir · ${esc(label)}">Parcourir</button></div></div>`;
const check=(id,label,on)=>`<label class="check"><input type="checkbox" id="${id}" ${on?"checked":""}>${esc(label)}</label>`;
const select=(id,label,items,v)=>`<label><span>${esc(label)}</span><select id="${id}">${Object.entries(items).map(([k,t])=>`<option value="${esc(k)}" ${String(v)===k?"selected":""}>${esc(t)}</option>`).join("")}</select></label>`;
const value=id=>$("#"+id)?.value.trim()||"";
function newStudy(s={},editing=false){
  previousStudy=editing?selected.id:null;
  switchTo("form",editing?"Dupliquer l’expérience":"Nouvelle expérience");
  const formEpoch=epoch;
  page.innerHTML=`<div class="steps"><span class="current">1. Données</span>${sym("forward")}<span>2. Plan expérimental</span></div>
  <div id="entry"><div class="panel"><h2>Expérience</h2><div class="grid">
  ${input("project","Projet",s.project||(origin==="home"?filter:""),'list="projectList"')}${input("name","Nom de l’expérience",s.name)}
  ${input("organism","Organisme",s.organism)}
  ${select("source","Point de départ",{fastq:"FASTQ ou FASTQ.gz",matrix:"Comptages bruts · TSV",bam:"Alignement Oakley · BAM"},s.source)}
  </div><datalist id="projectList">${[...new Set(home.studies.map(e=>e.spec.project))].map(x=>`<option value="${esc(x)}"></option>`).join("")}</datalist></div>
  <div class="panel"><h2>Fichiers locaux</h2><div id="inputs"></div>
  </div><div class="row spread footer"><small>Les fichiers restent à leur emplacement.</small><button class="primary" id="inspect">Vérifier les données</button></div></div>
  <div id="checked"></div>`;
  function showFields(){
    const src=value("source");
    $("#quantifier")?.closest("label").remove();
    $("#inputs").innerHTML=`<p>${src==="matrix"?"Le CSV contient sample_id, group, replicate et éventuellement batch. Le TSV commence par gene_id puis les identifiants des échantillons.":src==="fastq"?"Le CSV contient sample_id, group, replicate, fastq_r1 et, si nécessaire, fastq_r2 et batch. Chemins des lectures relatifs au CSV ou absolus.":"Choisissez le dossier contenant le run.json du module d’alignement et le dossier samples."}</p>
    <div class="grid section">${src==="bam"?pick("bam_dir","Dossier d’alignement",s.bam_dir,true):pick("samples_csv","Métadonnées des échantillons · CSV",s.samples_csv)}
    ${src==="matrix"?pick("matrix","Comptages bruts · TSV",s.matrix)+input("provenance","Provenance et méthode de comptage",s.provenance)+check("raw_counts","Je confirme des comptages bruts entiers, sans normalisation ni transformation.",s.raw_counts):
    src==="fastq"?pick("fasta","Génome · FASTA",s.fasta)+pick("annotation","Annotation · GTF pour le comptage",s.annotation)+input("genome_version","Version du génome",s.genome_version)+input("annotation_version","Version de l’annotation",s.annotation_version)+(s.source==="fastq"&&s.provenance?input("provenance","Provenance",s.provenance):""):""}</div>`;
    $("#inputs .grid").insertAdjacentHTML("beforeend",advancedInputs(s,src));
    if($("#quantifier"))$("#quantifier").onchange=()=>$("#cdnaBox").hidden=value("quantifier")!=="Salmon";
    if($("#quantifier"))$("#entry .panel:first-child .grid").append($("#quantifier").closest("label"));
    attachCatalog();
    $("#checked").innerHTML=""
  }
  showFields();
  const cached={};
  let savedQuantifier=s.analysis?.quantifier||"featureCounts";
  let source=value("source");
  $("#source").onchange=()=>{
    if($("#quantifier"))savedQuantifier=value("quantifier");
    cached[source]=[...$("#inputs").querySelectorAll("input")].map(e=>[e.id,e.value,e.checked]);
    source=value("source");showFields();
    if($("#quantifier")){$("#quantifier").value=savedQuantifier;$("#quantifier").onchange()}
    for(const [id,v,checked] of cached[source]||[]){$("#"+id).value=v;$("#"+id).checked=checked}
  };
  $("#inputs").oninput=()=>$("#checked").innerHTML="";
  const spec=()=>({
    ...Object.fromEntries(["project","name","organism","source","samples_csv","matrix","bam_dir",
      "fasta","annotation","annotation_version","genome_version","gmt","collection"].map(k=>[k,value(k)])),
    provenance:value("provenance"),analysis:analysisSpec(),
    raw_counts:!!$("#raw_counts")?.checked,
    batch:!!$("#batch")?.checked,
    contrasts:[...document.querySelectorAll(".contrast")].map(r=>({
      case:r.querySelector(".case").value,control:r.querySelector(".control").value
    })).filter(c=>c.case||c.control)
  });
  $("#inspect").onclick=async()=>{
    try{
      if(!value("project")||!value("name")||!value("organism")) throw Error("Renseignez le projet, l’expérience et l’organisme.");
      $("#inspect").disabled=true;$("#inspect").textContent="Vérification…";
      $("#entry").inert=true;
      const r=await api("/api/inspect",spec()),groups=[...new Set(r.samples.map(s=>s.group))];
      if(epoch!==formEpoch)return;
      const blocked=r.warnings.some(w=>/Confusion|un seul réplicat|simples et appariées/.test(w));
      let advice=groups.length<2||blocked?"Privilégiez le contrôle qualité ou l’exploration. Le plan actuel ne permet pas de lancer le modèle différentiel proposé.":"Une comparaison entre groupes est possible sous réserve de réplicats indépendants. Vérifiez le sens du contraste et les lots.";
      if(value("source")==="fastq" && !/\.gtf(\.gz)?$/i.test(value("annotation")))advice="Annotation GFF3 détectée. Sélectionnez le contrôle qualité ou l’alignement. Le comptage attend un GTF.";
      $("#entry").hidden=true;
      $("#back").setAttribute("aria-label","Modifier les données");
      $(".steps").firstElementChild.classList.remove("current");
      $(".steps").lastElementChild.classList.add("current");
      $("#checked").innerHTML=`<div class="panel">
      <h2>${r.samples.length} échantillon${r.samples.length>1?"s":""} · ${groups.length} groupe${groups.length>1?"s":""}</h2>${note(advice)}
      ${r.warnings.map(x=>note(x,"warn")).join("")}
      <div class="sampleCheck">${table(["Échantillon","Groupe","Réplicat","Batch"],r.samples.map(x=>tr([x.id,x.group,x.replicate,x.batch||"—"].map(esc))).join(""))}</div>
      </div><div class="panel"><h2>Comparaisons</h2><p>Un log2FC positif indique une expression plus élevée dans le groupe étudié. Laissez les deux champs vides pour une analyse sans contraste.</p>
      <div id="contrasts"></div>${groups.length>1?'<button id="addContrast" class="flat">＋ Ajouter un contraste</button>':""}
      ${check("batch","Inclure le batch dans le modèle",s.batch)}
      </div>${analysisForm(s,r.samples.length)}<div class="row spread footer"><button id="editInputs">${sym("back")}Modifier les données</button><button class="primary" id="create">Créer l’expérience</button></div>`;
      if(r.samples.length<15)$("#wgcna").disabled=true;
      attachCatalog();
      function add(c={}){
        let options=val=>`<option value="">Choisir…</option>`+groups.map(g=>`<option ${g===val?"selected":""} value="${esc(g)}">${esc(g)}</option>`).join("");
        $("#contrasts").insertAdjacentHTML("beforeend",`<div class="pair contrast section"><label>Groupe étudié<select class="case">${options(c.case)}</select></label><label>Référence<select class="control">${options(c.control)}</select></label><button class="flat" style="flex:0" data-remove="1" title="Retirer ce contraste">×</button></div>`)
      }
      if(groups.length>1){(s.contrasts?.length?s.contrasts:[{}]).forEach(add);$("#addContrast").onclick=()=>add()}
      $("#editInputs").onclick=()=>{
        s={...s,...spec()};
        $("#entry").hidden=false;
        $("#back").setAttribute("aria-label",$("#back").title);$("#checked").innerHTML="";
        $(".steps").firstElementChild.classList.add("current");
        $(".steps").lastElementChild.classList.remove("current");
        window.scrollTo(0,0)
      };
      $("#create").onclick=async()=>{
        try{let cfg=spec();
          if(cfg.contrasts.some(c=>!c.case||!c.control||c.case===c.control))throw Error("Chaque contraste demande deux groupes différents.");
          $("#create").disabled=true;
          const {id}=await api("/api/studies",cfg);
          if(epoch!==formEpoch)return;
          home=await api("/api/home");
          if(epoch===formEpoch){
            filter="";origin="home";searchText=stateFilter="";study(id)
          }
        }catch(e){toast(e.message);if($("#create"))$("#create").disabled=false}
      };
      window.scrollTo(0,0)
    }catch(e){toast(e.message)}finally{if(epoch===formEpoch){$("#entry").inert=false;$("#inspect").disabled=false;$("#inspect").textContent="Vérifier les données"}}
  }
}

function study(id){
  selected=byId(id); const s=selected.spec,prev=jobsFor(id),opt=prev[0]?.options;
  switchTo("study",s.name);
  const allowed=Object.fromEntries(Object.entries(modes).filter(([k])=>
    (k!=="de"||s.contrasts.length)&&
    (s.source==="fastq"||(s.source==="matrix"?["explore","de"].includes(k):!["qc","align"].includes(k)))));
  if(s.source==="fastq"&&!/\.gtf(\.gz)?$/i.test(s.annotation)){
    delete allowed.de;delete allowed.counts;delete allowed.explore
  }
  page.innerHTML=`<div class="row spread context"><div class="row">${fileIcon(s.source)}${esc(s.organism)} · ${esc(s.project)}</div><button id="clone">${sym("copy")}Dupliquer et modifier</button></div>
    ${prev.length?`<div class="panel lastRun row spread"><div><div class="row"><h2>Dernière exécution</h2>${badge(prev[0].status)}</div><p>${modes[opt.mode]} · ${date(prev[0].created)}</p></div>${previewLink(prev[0])}</div>`:""}
    <div class="panel"><h2>Lancer une analyse</h2>
    <p>${s.contrasts.length?esc(s.contrasts.map(c=>c.case+" vs "+c.control).join(" · "))+" · "+esc([...(s.batch?["batch"]:[]),...(s.analysis?.factors||[]),...(s.analysis?.numeric||[]),"groupe",...(s.analysis?.interaction?["interaction avec "+s.analysis.interaction+" au niveau "+s.analysis.level]:[])].join(" + ")):"Sans contraste. Dupliquez l’expérience pour ajouter une comparaison."}</p>
    <div class="grid">${select("mode","Étape finale",allowed,opt?.mode)}
    <div id="alphaBox">${input("alpha","Seuil de p ajustée",opt?.alpha||0.05,'type="number" step="0.01" min="0.001" max="0.99"')}</div>
    <div id="overhangBox">${input("overhang","Bases par côté de jonction · STAR",opt?.overhang||(s.organism==="Fictif"?59:100),'type="number" min="1"')}</div>
    <div id="strandBox">${select("strand","Orientation de la librairie",{"0":"Non orientée","1":"Directe","2":"Inverse"},opt?.strand||0)}</div></div>
    <div id="fastpBox">${check("fastp","Nettoyer avec fastp et contrôler avant / après",opt?.preprocess??false)}
    <div id="lenBox">${input("minlen","Longueur minimale en bases",opt?.min_length||15,'type="number" min="1"')}</div></div>
    <div id="advice"></div><div class="row spread"><small>Exécution locale · Nextflow</small><button class="primary" id="start">${sym("run")}Lancer l’analyse</button></div></div>
    <details class="panel"><summary>Fichiers et métadonnées</summary>${s.provenance?note(s.provenance):""}<pre>${esc(JSON.stringify(s,null,2))}</pre></details>
    ${prev.length>1?'<div class="panel"><h2>Exécutions précédentes</h2>'+jobTable(prev.slice(1))+'</div>':""}`;
  $("#clone").onclick=()=>newStudy(s,true);
  function advice(){
    let mode=value("mode"),raw=s.source==="fastq",clean=raw&&$("#fastp").checked;
    const a=s.analysis||{},salmon=a.quantifier==="Salmon"&&!["qc","align"].includes(mode);
    $("#alphaBox").hidden=mode!=="de";$("#overhangBox").hidden=salmon||!raw||mode==="qc";
    $("#strandBox").hidden=salmon||s.source==="matrix"||["align","qc"].includes(mode);
    $("#fastpBox").hidden=!raw;$("#lenBox").hidden=!clean;
    const steps=raw?(mode!=="align"||clean?["FastQC",...(clean?["fastp","FastQC"]:[]),"MultiQC"]:[]):[s.source==="bam"?"BAM":"Comptages bruts"];
    if(raw&&mode!=="qc"&&!salmon)steps.push("STAR","Samtools");
    if(s.source!=="matrix"&&!["align","qc"].includes(mode))steps.push(...(salmon?["Salmon","tximport"]:["featureCounts"]));
    if(["explore","de"].includes(mode))steps.push("PCA","Carte thermique");
    if(["explore","de"].includes(mode)&&a.wgcna)steps.push("WGCNA");
    if(mode==="de")steps.push(a.method||"DESeq2",...(s.gmt?["Enrichissement"]:[]),...(a.gsea?["GSEA"]:[]),...(a.splicing?["diffSplice"]:[]));
    $("#advice").innerHTML=[...steps,"Rapport"].map(t=>`<span>${esc(t)}</span>`).join(sym("forward"))
  }
  $("#mode").onchange=advice;$("#fastp").onchange=advice;advice();
  $("#start").onclick=async()=>{
    try{
      $("#start").disabled=true;
      const body={mode:value("mode"),preprocess:s.source==="fastq"&&$("#fastp").checked,min_length:+value("minlen"),overhang:+value("overhang"),strand:+value("strand"),alpha:+value("alpha")};
      let r=await api(`/api/studies/${id}/launch`,body);
      await openJob(r.id)
    }catch(e){if($("#start"))$("#start").disabled=false;toast(e.message)}
  }
}
async function openJob(id,plots=false){
  clearTimeout(timer);
  home=await api("/api/home");job=home.jobs.find(j=>j.id===id);selected=byId(job.study_id);contrast=1;offset=0;
  switchTo("job",selected.spec.name);
  tab=active(job.status)?"progress":job.status==="completed"?plots?"plots":"summary":"logs";
  await refresh()
}
async function refresh(){
  let epochNow=epoch,id=job.id;
  const r=await api("/api/jobs/"+id);if(view!=="job"||epochNow!==epoch)return;
  detail=r;if(!active(r.state)&&tab==="progress")tab=r.state==="completed"?"summary":"logs";
  if(job.status!==r.state){home=await api("/api/home");job=home.jobs.find(j=>j.id===id)}
  if(epochNow!==epoch)return;
  renderJob();
  if(active(r.state))timer=setTimeout(()=>refresh().catch(e=>toast(e.message)),2700)
}
function renderJob(){
  let d=detail,s=selected.spec,stats=d.stats,done=d.state==="completed",busy=active(d.state);
  let tabs={}; if(busy)tabs.progress="Progression";if(done)tabs.summary="Synthèse";
  if(d.files.some(f=>f.name.endsWith(".svg")))tabs.plots="Figures";
  if(stats?.contrasts.length)tabs.genes="Gènes";
  if(d.files.length)tabs.files="Fichiers";tabs.logs="Journal";
  const keepScroll=window.scrollY,logTop=$("#body pre")?.scrollTop;
  if(!tabs[tab])tab=Object.keys(tabs)[0];
  page.innerHTML=`<div class="row spread context">
    <div class="row">${badge(d.state)}<span title="${job.id}">${modes[job.options.mode]} · ${date(job.created)}</span></div>
    ${done?`<div class="row">${dl("results/report.html","Rapport HTML")}${d.files.some(f=>f.name==="results/report.pdf")?dl("results/report.pdf","PDF"):""}</div>`:busy?'<button id="cancel" class="danger">Annuler le calcul</button>':""}</div>
    ${job.error?note(job.error,"error"):""}
    <div class="tabs">${Object.entries(tabs).map(([v,t])=>`<button data-tab="${v}" aria-pressed="${v===tab}" class="${v===tab?"selected":""}">${esc(t)}</button>`).join("")}</div>
    ${stats?.contrasts.length&&["summary","genes","plots"].includes(tab)?`<div class="row contrastBar"><label for="contrast">Contraste</label><select class="small" id="contrast">${stats.contrasts.map((c,i)=>`<option value="${i+1}" ${contrast===i+1?"selected":""}>${esc(c.label)}</option>`).join("")}</select><small>p ajustée &lt; ${num(job.options.alpha)}</small></div>`:""}
    <div id="body"></div>`;
  if($("#contrast"))$("#contrast").onchange=()=>{contrast=+value("contrast");offset=0;renderJob()};
  if($("#cancel")){
    $("#cancel").disabled=d.state==="cancelling";
    $("#cancel").onclick=async()=>{clearTimeout(timer);$("#cancel").disabled=true;try{await api("/api/jobs/"+job.id+"/cancel",{})}finally{if(view==="job")await refresh()}}
  }
  let body=$("#body"),c=stats?.contrasts[contrast-1];
  if(tab==="progress"){
    body.innerHTML=`<section class="panel"><div class="row spread"><h2>${d.state==="queued"?"En attente du moteur local":d.state==="cancelling"?"Arrêt demandé":"Analyse en cours"}</h2><span class="tag">${d.steps.length} tâche(s) enregistrée(s)</span></div>
      <p>Vous pouvez fermer Oakley et retrouver cette analyse dans l’historique.</p></section>
      <pre>${esc(d.log||"Initialisation…")}</pre><div class="panel">${table(["Tâche","État","Durée"],[...d.steps].reverse().map(t=>tr([t.name,t.status,t.duration].map(esc))).join(""))}</div>`;
    let pre=$("pre");pre.scrollTop=pre.scrollHeight
  }
  if(tab==="logs")body.innerHTML=`<pre>${esc(d.log||"Aucun message.")}</pre><small class="break">${esc(d.path)}</small>`;
  if(busy){if(tab==="logs"&&logTop!=null)$("#body pre").scrollTop=logTop;window.scrollTo(0,keepScroll)}
  if(tab==="summary"){
    const run=d.run, metric=run.metrics,al=metric.align||(run.workflow==="align"?metric:null);
    body.innerHTML=`<div class="stats">${stat("Échantillons",num(Object.keys(run.samples).length))}${stats?stat("Gènes",num(stats.genes)):stat("Fichiers",d.files.length)}
      ${c?stat("Avec p ajustée",num(c.tested))+stat("Hausse ↑",num(c.up))+stat("Baisse ↓",num(c.down)):stat("Tâches",d.steps.length)}</div>
      ${c?`<div class="resultSplit"><div class="panel"><div class="row spread"><h2>Expression différentielle</h2><button class="flat" data-tab="genes">Voir le tableau</button></div>
        <p>${esc(stats.method||"DESeq2")} · ${esc(stats.design)}</p>
        ${table(["Gène","log2FC","p ajustée"],c.top.slice(0,5).map(r=>tr([esc(r.gene_id),fmt(r.log2FoldChange),fmt(r.padj)])).join(""))}</div>
        <div class="panel"><div class="row spread"><h2>Volcano plot</h2><button data-tab="plots" class="flat">Voir les figures</button></div><p>${esc(c.label)}</p><figure data-figure="volcano-${contrast}"></figure></div></div>`:""}
      ${c?.enrichment?.length?`<div class="panel"><h2>Enrichissement · ${esc(s.collection)}</h2>${table(["Ensemble","Taille","Retenus","p ajustée"],c.enrichment.map(r=>tr([esc(r.term),r.size,r.hits,fmt(r.padj)])).join(""))}</div>`:""}
      ${extraTables(stats,c,metric)}
      ${al?`<div class="panel"><h2>Alignement STAR</h2>${table(["Échantillon","Unité","Entrées","Uniques","Multiples","Sans alignement"],Object.entries(al).map(([k,a])=>tr([esc(run.samples[k]),a.unit==="pairs"?"paires":"lectures",num(a.input),num(a.unique),num(a.multiple),num(a.unmapped)])).join(""))}</div>`:""}
      <div class="panel"><h2>Échantillons</h2>${table(["Clé","Identifiant",stats?"Comptages":"Lectures après fastp"],Object.entries(run.samples).map(([key,name],i)=>{
        let n=stats?.libraries[i]?.total??metric[key]?.fastp?.after_filtering?.total_reads;
        return tr([esc(key),esc(name),n==null?"—":num(n)])}).join(""))}</div>
      ${run.warnings.length?`<details class="panel"><summary>${run.warnings.length} avertissement(s) à examiner</summary>${run.warnings.map(x=>note(x,"warn")).join("")}</details>`:""}
      <div class="panel"><h3>Provenance</h3>${s.provenance?note(s.provenance):""}<p>${Object.entries(run.versions).map(([k,v])=>esc(k+" "+v)).join(" · ")}</p><small class="break">${esc(d.path)}</small></div>`
  }

  if(tab==="plots"){
    let charts=[["pca","Analyse en composantes principales","Survolez les points pour identifier les échantillons et les groupes."],["volcano-"+contrast,"Volcano plot","Rouge · hausse, bleu · baisse, gris · hors seuil. Jusqu’à 5 000 points."],["heatmap","Carte thermique","Gènes les plus variables, centrés et réduits par ligne. Bleu · faible, rouge · élevé."]];
    body.innerHTML=charts.filter(([k])=>d.files.some(f=>f.name==="results/"+k+".svg")).map(([k,t,p])=>`<div class="panel"><div class="row spread"><h2>${t}</h2>${dl("results/"+k+".svg","SVG")}</div><p>${p}</p><figure data-figure="${k}"></figure></div>`).join("");
  }
  if(tab==="plots"||tab==="summary"){
    document.querySelectorAll("figure").forEach(async el=>{
      const blob=await api(fileUrl(job.id,"results/"+el.dataset.figure+".svg"),null,true);
      const svg=new DOMParser().parseFromString(fitScatter(await blob.text()),"image/svg+xml").documentElement;
      if(svg.localName!=="svg")throw Error("Figure indisponible");
      if(el.closest(".resultSplit"))svg.style.fontSize="17px";
      if(el.isConnected){el.replaceChildren(svg);if(tab==="plots")interactivePlot(el,svg)}
    })
  }
  if(tab==="genes"){
    offset=0;body.innerHTML=`<section class="panel"><div class="pair"><input id="search" placeholder="Identifiant ou symbole…" aria-label="Recherche de gène">${dl("results/analysis/DEG-"+contrast+".tsv","Tableau TSV")}</div><div id="geneTable"></div></section>`;
    if(c?.top?.length){
      $("#geneTable").insertAdjacentHTML("beforebegin",'<button class="flat section" id="stringFromGenes">Préparer une requête STRING avec les premiers gènes</button>');
      $("#stringFromGenes").onclick=()=>showResources("string",c.top.map(r=>r.symbol||r.gene_id).join(" "))
    }
    $("#search").oninput=()=>{offset=0;loadGenes()};loadGenes()
  }
  if(tab==="files"){
    body.innerHTML='<section class="panel"><input id="fileFilter" placeholder="Filtrer par nom ou extension…" aria-label="Filtre de fichiers"><div class="files"></div></section>';
    $("#fileFilter").oninput=()=>{
      let files=d.files.filter(f=>f.name.toLowerCase().includes(value("fileFilter").toLowerCase()));
      $(".files").innerHTML=table(["Fichier","Taille","Exporter"],files.map(f=>tr([esc(f.name),f.size>1048576?(f.size/1048576).toFixed(1)+" Mio":Math.ceil(f.size/1024)+" Kio",dl(f.name)])).join("")||`<tr><td colspan="3" class="quiet">Aucun fichier trouvé.</td></tr>`)
    };$("#fileFilter").oninput()
  }
}
function fmt(v){return v==null||v==="NA"?"—":Number(v).toPrecision(4)}
let queryId=0;
async function loadGenes(){
  let id=++queryId;
  let data=await api(`/api/jobs/${job.id}/genes?contrast=${contrast}&offset=${offset}&search=${encodeURIComponent(value("search"))}`);
  if(id!==queryId||!$("#geneTable"))return;
  $("#geneTable").innerHTML=`<div class="row spread section"><small>${num(data.total)} résultat${data.total===1?"":"s"} · ${data.total?offset+1:0} à ${offset+data.rows.length}</small><div class="tools"><button id="prev" aria-label="Page précédente" ${offset===0?"disabled":""}>←</button><button id="next" aria-label="Page suivante" ${offset+50>=data.total?"disabled":""}>→</button></div></div>`+
    table(["Gène","Symbole","Biotype","Moyenne","log2FC","p","p ajustée"],data.rows.map(r=>tr([esc(r.gene_id),esc(r.symbol||"—"),esc(r.biotype||"—"),fmt(r.baseMean),fmt(r.log2FoldChange),fmt(r.pvalue),fmt(r.padj)])).join(""));
  $("#prev").onclick=()=>{offset-=50;loadGenes()};$("#next").onclick=()=>{offset+=50;loadGenes()}
}
document.addEventListener("click",async ev=>{
  let el=ev.target.closest("button,[data-study],[data-job]");if(!el)return;
  let d=el.dataset;
  try{
    if(el.id==="back"){
      if(view==="form"&&$("#editInputs")){$("#editInputs").click();return}
      if(view==="job")study(selected.id);
      else if(view==="form"&&previousStudy)study(previousStudy);
      else if(origin==="resources")await showResources();
      else if(["help","examples"].includes(origin))showInfo(origin);
      else await library(origin==="history",filter,true)
    }
    if(el.id==="new")newStudy();
    if(d.project)await library(false,d.project);
    if(d.nav==="resources"){await showResources();return}
    if(d.nav){if(["examples","help"].includes(d.nav))showInfo(d.nav);else await library(d.nav==="history")}
    if(d.study){home=await api("/api/home");study(d.study)}
    if(d.demo)newStudy(await api("/api/demo?public="+(d.demo==="public")+"&extended="+(d.demo==="extended")));
    if(d.remove)el.closest(".contrast").remove();
    if(d.pick){
      if(!bridge){toast("Saisissez le chemin absolu dans le champ.");return}
      let p=await bridge.postMessage({action:"pick",folder:d.folder});
      if(p){$("#"+d.pick).value=p;$("#"+d.pick).dispatchEvent(new Event("input",{bubbles:true}))}
    }
    if(d.job)await openJob(d.job,d.plot!==undefined);
    if(d.tab){tab=d.tab;renderJob();window.scrollTo(0,0);$(`.tabs [data-tab="${tab}"]`)?.focus({preventScroll:true})}
    if(d.save)await save(d.save)
  }catch(e){toast(e.message||e)}
});
document.addEventListener("keydown",ev=>{
  if(ev.key==="Enter"&&ev.target.matches("tr[data-job]"))ev.target.click();
  const search=$("#query")||$("#search")||$("#fileFilter");
  if(ev.key==="Escape"){
    if(document.body.classList.contains("menuOpen"))menu(false);
    else if(search&&ev.target===search){search.value="";search.dispatchEvent(new Event("input"))}
  }
  if(!home||!(ev.metaKey||ev.ctrlKey))return;
  if(ev.key.toLowerCase()==="f"&&search){ev.preventDefault();search.focus();search.select()}
  if(ev.key.toLowerCase()==="n"&&view!=="form"){ev.preventDefault();newStudy()}
});
window.addEventListener("unhandledrejection",e=>toast(e.reason?.message||"Erreur du service local"));
library();
