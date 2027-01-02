"use strict";
const $=s=>document.querySelector(s), page=$("#page");
let token=location.hash.slice(1);
history.replaceState(null,"","/");
const bridge=window.webkit?.messageHandlers?.oakley;
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const active=s=>["queued","running","cancelling"].includes(s);
const modes={de:"Expression différentielle",explore:"Exploration",counts:"Comptage",align:"Alignement",qc:"Contrôle qualité"};
const statusNames={completed:"Terminée",failed:"Échec",running:"En cours",queued:"En attente",cancelled:"Annulée",cancelling:"Annulation"};
const badge=s=>`<span class="badge ${s||''}">${statusNames[s]||"Prête"}</span>`;
const num=x=>Number(x).toLocaleString("fr-FR");
// String(number) retains all the significant digits needed to recover the value.
const threshold=x=>document.documentElement.lang==="fr"?String(x).replace(".",","):String(x);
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
async function renewSession(){
  const key="oakley.reload";
  const headers={};
  if(token)headers.Authorization="Bearer "+token;
  else{
    try{
      if(performance.getEntriesByType("navigation")[0]?.type!=="reload")return;
      headers["X-Oakley-Reload"]=sessionStorage.getItem(key)||""
    }catch{return}
    if(!headers["X-Oakley-Reload"])return
  }
  const r=await fetch("/api/session/refresh",{method:"POST",headers,cache:"no-store"});
  if(!r.ok)return;
  const session=await r.json();
  token=session.token;
  try{sessionStorage.setItem(key,session.ticket)}catch{}
}
const sessionReady=renewSession().catch(()=>{});
setInterval(()=>{if(token)renewSession().catch(()=>{})},30*60*1000);
async function api(url,data,binary=false){
  await sessionReady;
  let r=await fetch(url,{headers:{Authorization:"Bearer "+token,"Content-Type":"application/json"},method:data?"POST":"GET",body:data?JSON.stringify(data):undefined});
  if(r.status===403)throw Object.assign(Error("Session invalide"),{session:true});
  if(!r.ok){let msg=await r.json().catch(()=>({})); throw Error(Array.isArray(msg.detail)?msg.detail.map(x=>x.loc.slice(1).join(" / ")+" · "+x.msg).join("\n"):(msg.detail||"Le service local ne répond pas."))}
  return binary?r.blob():r.json()
}
const byId=id=>home.studies.find(s=>s.id===id);
const revisionLabel=s=>s.revision ? "Version "+s.revision : "Archive V2";
const jobsFor=id=>home.jobs.filter(r=>r.study_id===id);
const fileUrl=(id,name)=>`/api/jobs/${id}/file?name=${encodeURIComponent(name)}`;
const dl=(name,title="")=>`<button data-save="${esc(name)}" class="${title?'primary':'flat'}" title="Enregistrer ${esc(name)}">${download} ${esc(title)}</button>`;
async function save(name, url=fileUrl(job.id,name),selection=null){
  if(bridge){let saved=await bridge.postMessage({action:"save",url,name,...(selection?{selection:JSON.stringify(selection)}:{})});if(saved) toast("Fichier enregistré dans "+saved)}
  else{let a=document.createElement("a");a.href=URL.createObjectURL(await api(url,selection,true));a.download=name.split("/").pop();a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)}
}

const glyph={
  pin:"M15 3l6 6-3 1-4 5v4l-1 1-9-9 1-1h4l5-4zM8 16l-5 5",
  sort:"M4 5h16M4 11h10M4 17h5m8-5v9m-3-3 3 3 3-3",
  layers:"M3 8l9-5 9 5-9 5zM3 12l9 5 9-5M3 16l9 5 9-5",
  settings:"M3 6h6m4 0h8M3 12h11m4 0h3M3 18h3m4 0h11M13 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M18 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0M10 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
  close:"M6 6l12 12M6 18 18 6",
  qc:"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 11l3 3 5-6",
  document:"M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h4",
  explore:"M4 3v17h17M8 9h.4m4-3h.4m-3 6h.4m7 1h.4m-3 3h.4",
  network:"M4 16l7-9m2 0 7 9M6 18h12M14 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0M6 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0M22 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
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
const labels={workflows:"Workflows",preferences:"Réglages",home:"Expériences",history:"Historique",resources:"Ressources",examples:"Exemples",help:"Aide et raccourcis"};
const projects=()=>[...new Set(home.studies.map(s=>s.spec.project))];
const fold=x=>x.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
let searchText="",stateFilter="",origin="home",previousStudy,previewCache;
$("#new").insertAdjacentHTML("afterbegin",sym("plus"));
glyph.workflows="M3 3h6v6H3zM15 15h6v6h-6zM6 9v7q0 2 2 2h7M9 6h7q2 0 2 2v7";
$("#preferences").insertAdjacentHTML("afterbegin",sym("settings"));
$("#help").insertAdjacentHTML("afterbegin",sym("help"));
$("#back").innerHTML=sym("back");
function switchTo(v,label){
  drafts.leave();
  clearTimeout(timer);page.onclick=null;view=v;epoch++;
  document.body.dataset.view=v;
  drafts.paint();
  delete document.body.dataset.section;
  page.removeAttribute("role");
  page.removeAttribute("aria-labelledby");
  if(narrow.matches)menu(false);
  $("#toast").hidden=true;
  $("#workspaceTabs").hidden=true;
  $("#workspaceTabs").replaceChildren();
  $("#subtitle").hidden=true;
  $("#clone").hidden=v!=="study";
  $("#clone").onclick=null;
  const path=[];
  if(["job","study","form"].includes(v)){
    const parent=v==="form"?origin:"home";
    path.push(`<button data-nav="${parent}">${labels[parent]}</button>`);
    if(v!=="form")path.push(`<button data-project="${esc(selected.spec.project)}">${esc(selected.spec.project)}</button>`);
  }else if(v==="home"&&filter)path.push('<button data-nav="home">Expériences</button>');
  path.push(`<span aria-current="page">${esc(label)}</span>`);
  $("#crumbs").innerHTML=path.join(sym("forward"));
  page.setAttribute("aria-busy","false");
  $("h1").textContent=label;
  $("h1").focus({preventScroll:true});
  $("#new").hidden=["job","study","form"].includes(v);
  $("#back").hidden=!$("#new").hidden;
  const returnsToStudy=(v==="job"&&origin!=="history")||(v==="form"&&previousStudy);
  $("#back").title=returnsToStudy?"Revenir à l’expérience":labels[origin];
  $("#back").setAttribute("aria-label",$("#back").title);
  window.scrollTo(0,0);
  const navKey=labels[v]?v:v==="form"?origin:"home";
  const activeProject=["job","study"].includes(v)?selected.spec.project:filter;
  $("#nav").innerHTML=["home","history","workflows","resources","examples"].map(k=>`<button data-nav="${k}" ${k===navKey&&!(k==="home"&&activeProject)?'aria-current="page"':""}>${sym(k)}${labels[k]}</button>`).join("");
  $("#preferences").setAttribute("aria-current",String(v==="preferences"));
  $("#help").setAttribute("aria-current",String(v==="help"));
  $(".projectLabel").hidden=!home.studies.length;
  $("#projects").innerHTML=projects().map(p=>`<button ${activeProject===p&&navKey==="home"?'aria-current="page"':""} data-project="${esc(p)}">${sym("folder")}<span>${esc(p)}</span></button>`).join("");
  $("#free").textContent=num(home.free)+" Gio disponibles";
}
function jobTable(jobs){
  if(!jobs.length)return '<p class="quiet">Aucune exécution pour le moment.</p>';
  return table(["Expérience","Analyse","Lancement","État",""],jobs.map(j=>tr([
    esc(byId(j.study_id).spec.name)+" · "+revisionLabel(byId(j.study_id)),modes[j.options.mode],date(j.created),badge(j.status),sym("forward")],`data-job="${j.id}" tabindex="0"`)).join(""))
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
  const item=byId(j.study_id),s=item.spec;
  const simple=`<div class="recentLine">Dernière analyse ${badge(j.status)}<span>${date(j.created)}</span></div>
    <h2>${esc(s.name)}</h2><small>${esc(s.project)} · ${revisionLabel(item)}</small>`;
  target.classList.add("textPreview");
  target.innerHTML=`<div>${simple}<p>${modes[j.options.mode]}</p></div>${previewLink(j)}`;
  if(j.status!=="completed")return;
  try{
    if(previewCache?.id!==j.id){
      const res=await api("/api/jobs/"+j.id);
      if(!target.isConnected)return;
      const c=res.stats?.contrasts[0];
      const key=c?"volcano-1":"pca";
      if(!res.files.some(f=>f.name===`results/${key}.svg`))return;
      const blob=await api(fileUrl(j.id,`results/${key}.svg`),null,true);
      // Keep exported coordinates with larger labels for the preview.
      const svg=fitScatter(await blob.text()).replace("background:white;font:12px sans-serif;fill:#253958","background:none;font:17px sans-serif;fill:#56667c")
        .replaceAll('r="2.8"','r="3.9"');
      previewCache={id:j.id,c,svg};
    }
    if(!target.isConnected)return;
    target.classList.remove("textPreview");
    const {c,svg}=previewCache;
    const url=URL.createObjectURL(new Blob([svg],{type:"image/svg+xml"}));
    target.innerHTML=`<div>${simple}${c?`<p>${esc(c.label)} · p ajustée &lt; ${threshold(j.options.alpha)}</p>
      <div class="directions"><span class="up">${num(c.up)} en hausse</span><span class="down">${num(c.down)} en baisse</span></div>`:`<p>${modes[j.options.mode]}</p>`}
      ${previewLink(j)}</div>
      <button class="previewPlot" data-job="${j.id}" data-plot title="Ouvrir les figures"><img alt="${c?"Volcano plot du premier contraste":"Analyse en composantes principales"}"></button>`;
    const img=target.querySelector("img");
    img.onload=img.onerror=()=>URL.revokeObjectURL(url);
    img.src=url
  }catch(e){if(target.isConnected)toast("Aperçu indisponible. "+e.message)}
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
    <h2>Organiser la bibliothèque</h2>
    <p>L’épingle place une expérience en tête de liste, y compris ses futures versions. Le bouton à droite indique le nombre de versions visibles. Ouvrez-le pour retrouver les précédentes. Les filtres s’appliquent à chaque version avant leur regroupement.</p>
    <h2>Retrouver les résultats</h2><p>Dans <button class="flat" data-nav="history">Historique</button> ouvrez une exécution pour suivre sa progression, lire son journal ou télécharger un fichier. Le rapport HTML peut être imprimé en PDF depuis le navigateur.</p>
    <h2>Parcourir une expérience</h2><p>Consultez les données et le plan enregistrés, puis sélectionnez une étape dans Pipeline pour afficher ses entrées et sorties. Résultats réunit les exécutions de cette version. Une archive V2 reste consultable. Utilisez Créer une version pour la relancer.</p>
    <h2>Modifier le pipeline</h2><p>Utilisez Ajouter pour compléter le parcours. Cliquez sur une étape pour régler ses paramètres ou la retirer. Déplacez les étapes à poignée avec les flèches du panneau ou par glisser-déposer. Les analyses par contraste accompagnent l’expression différentielle.</p>
    <p>Vérifier le plan contrôle les dépendances et les métadonnées. Dans Modèles, enregistrez un parcours pour le réutiliser sur des données compatibles.</p>
    <h2>Suivre une analyse</h2><p>Le bouton d’activité en haut de la fenêtre permet de retrouver une analyse. Progression indique les tâches soumises et les échantillons terminés. Les mesures CPU et mémoire concernent tout le Mac. Journal permet de télécharger les journaux disponibles.</p>
    <h2>Reprendre le travail</h2><p>Ouvrez Brouillons pour retrouver les formulaires et pipelines enregistrés sur ce Mac. Une expérience validée conserve son plan d’origine. Le pipeline reprend les réglages en attente de lancement.</p>
    <h2>Atelier de résultats</h2><p>Dans une analyse différentielle terminée, ouvrez Atelier pour tracer un gène, consulter la PCA, comparer les exécutions et composer un rapport. Les seuils de comparaison filtrent les résultats déjà calculés.</p>
    <h2>Transférer une expérience</h2><p>Dans Données, exportez sa configuration. Utilisez Stockage local pour ouvrir la copie sur un autre ordinateur. Adaptez les chemins aux fichiers disponibles.</p>
    <h2>Raccourcis</h2><p><kbd>⌘ K</kbd> Recherche globale</p><p><kbd>⌘ \\</kbd> Afficher ou masquer la navigation</p><p><kbd>⌘ F</kbd> Rechercher dans la liste affichée</p><p><kbd>⌘ N</kbd> Créer une expérience</p><p><kbd>Échap</kbd> Fermer le menu ou effacer une recherche</p>
    <h2>Stockage local</h2><p>Gardez les données importées à leur emplacement. Les résultats sont enregistrés dans le dossier suivant.</p><code class="break">${esc(home.location)}</code></div>`
}
const input=(id,label,v="",extra="")=>`<label class="${id==="provenance"?"wide":""}"><span>${esc(label)}</span><input id="${id}" value="${esc(v)}" ${extra}></label>`;
const pick=(id,label,v="",folder=false)=>`<div class="wide"><label for="${id}">${esc(label)}</label><div class="pick">
  <input id="${id}" data-path="${folder?"folder":"file"}" placeholder="${bridge?"Chemin local…":"Chemin absolu"}" value="${esc(v)}">
  ${bridge?`<button type="button" data-pick="${id}" data-folder="${folder?'yes':'no'}" aria-label="Parcourir · ${esc(label)}">Parcourir</button>`:""}</div></div>`;
const check=(id,label,on)=>`<label class="check"><input type="checkbox" id="${id}" ${on?"checked":""}>${esc(label)}</label>`;
const select=(id,label,items,v)=>`<label><span>${esc(label)}</span><select id="${id}">${Object.entries(items).map(([k,t])=>`<option value="${esc(k)}" ${String(v)===k?"selected":""}>${esc(t)}</option>`).join("")}</select></label>`;
const value=id=>$("#"+id)?.value.trim()||"";
function newStudy(s={},editing=false,resume=null){
  const parentId=editing?(resume?.parent||selected.id):null;
  previousStudy=parentId;
  const draftKey=resume?.key||"form:"+drafts.uid();
  let signature=resume?.signature;
  switchTo("form",editing?"Nouvelle version de l’expérience":"Nouvelle expérience");
  const formEpoch=epoch;
  page.innerHTML=`<div class="steps"><span class="current">1. Données</span>${sym("forward")}<span>2. Plan expérimental</span><small role="status" id="formState"></small></div>
  <div id="entry"><div class="panel"><h2>Expérience</h2><div class="grid">
  ${input("project","Projet",s.project||(origin==="home"?filter:""),'list="projectList"')}${input("name","Nom de l’expérience",s.name)}
  ${input("organism","Organisme",s.organism)}
  ${select("source","Point de départ",{fastq:"FASTQ ou FASTQ.gz",matrix:"Comptages bruts · TSV",bam:"Alignement Oakley · BAM"},s.source)}
  </div><datalist id="projectList">${[...new Set(home.studies.map(e=>e.spec.project))].map(x=>`<option value="${esc(x)}"></option>`).join("")}</datalist></div>
  <div class="panel"><h2>Fichiers locaux</h2><div id="inputs"></div>
  </div><div class="row spread footer formActions"><div id="validation" role="status" hidden></div><small>Les fichiers restent à leur emplacement.</small><button class="primary" id="inspect">Vérifier les données</button></div></div>
  <div id="checked"></div>`;
  function showFields(){
    const src=value("source");
    $("#validation").hidden=true;
    $("#quantifier")?.closest("label").remove();
    $("#inputs").innerHTML=`<p>${src==="matrix"?"Aucun FASTA ni GTF requis. Le CSV contient sample_id, group, replicate et éventuellement batch. Le TSV commence par gene_id puis les identifiants des échantillons. Ajoutez le GMT après vérification.":src==="fastq"?"Le CSV contient sample_id, group, replicate, fastq_r1 et, si nécessaire, fastq_r2 et batch. Chemins des lectures relatifs au CSV ou absolus.":"Choisissez le dossier contenant le run.json du module d’alignement et le dossier samples."}</p>
    <div class="grid section">${src==="bam"?pick("bam_dir","Dossier d’alignement",s.bam_dir,true):pick("samples_csv","Métadonnées des échantillons · CSV",s.samples_csv)}
    ${src==="matrix"?pick("matrix","Comptages bruts · TSV",s.matrix)+input("provenance","Provenance et méthode de comptage",s.provenance)+check("raw_counts","Je confirme des comptages bruts entiers, sans normalisation ni transformation.",s.raw_counts):
    src==="fastq"?pick("fasta","Génome · FASTA",s.fasta)+pick("annotation","Annotation · GTF pour le comptage",s.annotation)+input("genome_version","Version du génome",s.genome_version)+input("annotation_version","Version de l’annotation",s.annotation_version)+(s.source==="fastq"&&s.provenance?input("provenance","Provenance",s.provenance):""):""}</div>`;
    $("#inputs .grid").insertAdjacentHTML("beforeend",advancedInputs(s,src));
    if($("#quantifier"))$("#entry .panel:first-child .grid").append($("#quantifier").closest("label"));
    attachCatalog();
    studio.inputs(src);
    $("#checked").innerHTML=""
  }
  showFields();
  const cached={...resume?.cached};
  let savedQuantifier=resume?.quantifier||s.analysis?.quantifier||"featureCounts";
  let source=value("source");
  $("#source").onchange=()=>{
    if($("#quantifier"))savedQuantifier=value("quantifier");
    cached[source]=[...$("#inputs").querySelectorAll("input")].map(e=>[e.id,e.value,e.checked]);
    source=value("source");showFields();
    if($("#quantifier"))$("#quantifier").value=savedQuantifier;
    for(const [id,v,checked] of cached[source]||[]){
      const field=document.getElementById(id);
      if(field){field.value=v;field.checked=checked}
    }
  };
  $("#inputs").oninput=()=>$("#checked").innerHTML="";
  const spec=(draft=false)=>({
    ...Object.fromEntries(["project","name","organism","source","samples_csv","matrix","bam_dir",
      "fasta","annotation","annotation_version","genome_version","gmt","collection"].map(k=>[k,value(k)])),
    provenance:value("provenance"),analysis:analysisSpec(),
    raw_counts:!!$("#raw_counts")?.checked,
    batch:!!$("#batch")?.checked,
    contrasts:[...document.querySelectorAll(".contrast")].map(r=>({
      case:r.querySelector(".case").value,control:r.querySelector(".control").value
    })).filter(c=>draft||c.case||c.control)
  });
  drafts.watch(draftKey);
  function saveForm(){
    if(epoch!==formEpoch)return;
    const plan=!!$("#create"),data=spec(true);
    if(!plan){
      // Controls for the second screen have not been mounted yet.
      for(const key of ["batch","contrasts","gmt","collection"])data[key]=s[key];
      const analysis={...s.analysis};
      for(const key of ["quantifier","transcriptome","gene_map"])
        if($("#"+key))analysis[key]=data.analysis[key];
      data.analysis=analysis
    }
    const fields=Object.fromEntries([...page.querySelectorAll("input[id],select[id]")].map(el=>
      [el.id,el.type==="checkbox"?el.checked:el.value]));
    drafts.put(draftKey,{parent:parentId,spec:data,plan,signature,fields,cached,quantifier:savedQuantifier})
  }
  function restoreFields(container){
    if(!resume)return;
    for(const field of container.querySelectorAll("input[id],select[id]")){
      const saved=resume.fields?.[field.id];
      if(saved===undefined||field.disabled)continue;
      if(field.type==="checkbox")field.checked=saved;
      else field.value=saved
    }
  }
  restoreFields($("#entry"));
  for(const area of [$("#entry"),$("#checked")]){
    area.addEventListener("input",saveForm);
    area.addEventListener("change",saveForm);
  }
  $("#checked").addEventListener("click",e=>{
    const remove=e.target.closest("[data-remove]");
    if(remove)remove.closest(".contrast").remove();
    if(remove||e.target.closest("#addContrast"))saveForm()
  });
  $("#inspect").onclick=async()=>{
    const status=$("#validation");
    status.className="note";status.hidden=false;
    status.textContent=value("source")==="matrix"?"Vérification du plan et de chaque ligne de comptages…":"Vérification des fichiers et du plan…";
    try{
      if(!value("project")||!value("name")||!value("organism")) throw Error("Renseignez le projet, l’expérience et l’organisme.");
      $("#inspect").disabled=true;$("#inspect").textContent="Vérification…";
      document.querySelectorAll("#entry .panel").forEach(panel=>panel.inert=true);
      const parent=editing?"?parent_id="+encodeURIComponent(parentId):"";
      const r=await studio.task("validate"+parent,spec());
      status.hidden=true;
      const groups=[...new Set(r.samples.map(s=>s.group))];
      if(epoch!==formEpoch)return;
      const changedSinceDraft=signature&&signature!==r.plan_signature;
      signature=signature||r.plan_signature;
      const blocked=r.warnings.some(w=>/Confusion|un seul réplicat|simples et appariées/.test(w));
      let advice=groups.length<2||blocked?"Privilégiez le contrôle qualité ou l’exploration. Le plan actuel ne permet pas de lancer le modèle différentiel proposé.":"Une comparaison entre groupes est possible sous réserve de réplicats indépendants. Vérifiez le sens du contraste et les lots.";
      if(value("source")==="fastq" && !/\.gtf(\.gz)?$/i.test(value("annotation")))advice="Annotation GFF3 détectée. Sélectionnez le contrôle qualité ou l’alignement. Le comptage attend un GTF.";
      $("#entry").hidden=true;
      $("#back").setAttribute("aria-label","Modifier les données");
      $(".steps").firstElementChild.classList.remove("current");
      $(".steps span:last-of-type").classList.add("current");
      $("#checked").innerHTML=`<div class="panel">
      <h2>${r.samples.length} échantillon${r.samples.length>1?"s":""} · ${groups.length} groupe${groups.length>1?"s":""}</h2>${note(advice)}
      ${r.matrix_sha256?`<details><summary>Matrice vérifiée · SHA-256</summary><code class="break">${esc(r.matrix_sha256)}</code></details>`:""}
      ${changedSinceDraft?note("Les entrées ont changé depuis le brouillon. Revérifiez les échantillons et les contrastes avant de créer la version.","warn"):""}
      ${r.changes.length?`<details class="note warn" open><summary>Changements depuis la version d’origine (${num(r.changes.length)})</summary>
        <ul class="sampleCheck">${r.changes.map(x=>`<li>${esc(x)}</li>`).join("")}</ul></details>`:""}
      ${r.warnings.map(x=>note(x,"warn")).join("")}
      ${studio.balance(r.samples)}
      <div class="sampleCheck" tabindex="0" role="region" aria-label="Échantillons">${table(["Échantillon","Groupe","Réplicat","Batch"],r.samples.map(x=>tr([x.id,x.group,x.replicate,x.batch||"—"].map(esc))).join(""))}</div>
      </div><div class="panel"><h2>Comparaisons</h2><p>Un log2FC positif indique une expression plus élevée dans le groupe étudié. Laissez les deux champs vides pour une analyse sans contraste.</p>
      <div id="contrasts"></div>${groups.length>1?'<button id="addContrast" class="flat">＋ Ajouter un contraste</button>':""}
      ${check("batch","Inclure le batch dans le modèle",s.batch)}
      </div>${analysisForm(s,r.samples.length)}<div class="row spread footer formActions"><button id="editInputs">${sym("back")}Modifier les données</button><button class="primary" id="create">${editing?"Enregistrer la version":"Créer l’expérience"}</button></div>`;
      if(r.samples.length<15)$("#wgcna").disabled=true;
      attachCatalog();
      function add(c={}){
        let options=val=>`<option value="">Choisir…</option>`+groups.map(g=>`<option ${g===val?"selected":""} value="${esc(g)}">${esc(g)}</option>`).join("");
        $("#contrasts").insertAdjacentHTML("beforeend",`<div class="pair contrast section"><label>Groupe étudié<select class="case">${options(c.case)}</select></label><label>Référence<select class="control">${options(c.control)}</select></label><button class="flat" style="flex:0" data-remove="1" title="Retirer ce contraste">×</button></div>`)
      }
      if(groups.length>1){(s.contrasts?.length?s.contrasts:[{}]).forEach(add);$("#addContrast").onclick=()=>add()}
      restoreFields($("#checked"));resume=null;
      $("#editInputs").onclick=()=>{
        s={...s,...spec(true)};signature=null;
        $("#entry").hidden=false;
        $("#back").setAttribute("aria-label",$("#back").title);$("#checked").innerHTML="";
        $(".steps").firstElementChild.classList.add("current");
        $(".steps span:last-of-type").classList.remove("current");
        saveForm();window.scrollTo(0,0)
      };
      const createLabel=$("#create").textContent;
      $("#create").onclick=async()=>{
        try{let cfg=spec();
          if(cfg.contrasts.some(c=>!c.case||!c.control||c.case===c.control))throw Error("Chaque contraste demande deux groupes différents.");
          $("#create").disabled=true;
          $("#checked").inert=true;
          $("#create").textContent="Contrôle final et enregistrement…";
          const submitted=drafts.get(draftKey);
          const params=new URLSearchParams({plan_signature:r.plan_signature});
          if(editing)params.set("parent_id",parentId);
          const {id}=await studio.task("save-study?"+params,cfg);
          if(submitted===drafts.get(draftKey)){
            drafts.put(draftKey,null);drafts.background()
          }
          if(epoch!==formEpoch)return;
          home=await api("/api/home");
          if(epoch===formEpoch){
            filter="";origin="home";resetLibrary();study(id)
          }
        }catch(e){if(epoch===formEpoch){toast(e.message);$("#checked").inert=false;$("#create").disabled=false;$("#create").textContent=createLabel}}
      };
      saveForm();window.scrollTo(0,0)
    }catch(e){
      if(epoch===formEpoch){
        status.hidden=false;status.className="note warn";status.textContent=e.message;
        status.scrollIntoView({block:"nearest"})
      }
    }finally{
      if(epoch===formEpoch){
        document.querySelectorAll("#entry .panel").forEach(panel=>panel.inert=false);
        $("#inspect").disabled=false;$("#inspect").textContent="Vérifier les données"
      }
    }
  };
  if(resume?.plan)$("#inspect").click()
}

let geneSearch="",fileSearch="",resultState,geneFilters={},geneChecks=new Map();
function showGeneMatches(query,significant=false){
  geneSearch=query;offset=0;
  geneFilters={significant,exact:Boolean(query),sort:"",descending:false};
  $('.tabs [data-tab="genes"]').click()
}
function restoreContrast(number){
  contrast=number;
  const prior=resultState.genes?.[contrast];
  geneSearch=prior?.query||"";offset=prior?.offset||0;geneFilters={...prior?.filters}
}
function rememberResults(){
  if(view!=="job"||!job)return;
  resultState.genes[contrast]={query:geneSearch,offset,filters:geneFilters};
  Object.assign(resultState,{contrast,fileSearch,tab});
  drafts.put("result:"+job.id,resultState)
}
async function openJob(id,plots=false,direct=false){
  clearTimeout(timer);
  const current=epoch, data=await api("/api/home");
  if(current!==epoch)return;
  if(job?.id!==id)geneChecks.clear();
  home=data;job=home.jobs.find(j=>j.id===id);selected=byId(job.study_id);contrast=1;offset=0;
  resultState=JSON.parse(JSON.stringify(drafts.get("result:"+id)||{genes:{},figures:{}}));
  restoreContrast(resultState.contrast||1);
  fileSearch=resultState.fileSearch||"";
  switchTo("job",selected.spec.name);
  renderWorkspaceTabs("results");
  page.setAttribute("role","tabpanel");
  page.setAttribute("aria-labelledby","section-results");
  tab=active(job.status)?"progress":job.status==="completed"?plots?"plots":"summary":"progress";
  if(!direct&&!plots&&job.status==="completed"&&resultState.tab)tab=resultState.tab;
  if(active(job.status))monitor.track(id,job.status);
  page.innerHTML="<p>Ouverture du suivi…</p>";
  await refresh()
}
let refreshId=0;
async function refresh(){
  const stamp=++refreshId;clearTimeout(timer);
  const current=epoch;
  try{
    await updateJob(stamp)
  }catch(e){
    if(epoch!==current||stamp!==refreshId)return;
    toast("Suivi indisponible. Nouvelle tentative automatique. "+e.message);
    timer=setTimeout(refresh,5000)
  }
}
async function updateJob(stamp){
  let epochNow=epoch,id=job.id;
  const r=await api("/api/jobs/"+id);if(view!=="job"||epochNow!==epoch||stamp!==refreshId)return;
  detail=r;
  if(!active(r.state)&&$("#cancelDialog").open)$("#cancelDialog").close();
  if(job.status!==r.state){
    const data=await api("/api/home");
    if(epochNow!==epoch||stamp!==refreshId)return;
    home=data;job=home.jobs.find(j=>j.id===id)
  }
  if(epochNow!==epoch||stamp!==refreshId)return;
  if(active(r.state)&&$("#body")&&$(".tabs [data-tab=progress]")&&$("#cancel")&&
      $("#cancel").disabled===(r.state==="cancelling")&&$(".context .badge")?.classList.contains(r.state)){
    // Leave the tab bar and cancellation control mounted during a poll.
    const pre=$("#body pre"),top=pre?.scrollTop,follow=pre&&pre.scrollHeight-pre.clientHeight-top<12;
    const warning=$("#body .runWarnings")?.open,focus=document.activeElement;
    const focusTarget=focus?.dataset?.tab;
    if(tab==="progress"){
      $("#body").innerHTML=progressPanel(r);
      if(warning===false&&$("#body .runWarnings"))$("#body .runWarnings").open=false;
      if(focus?.id==="jumpStage")$("#jumpStage")?.focus({preventScroll:true});
      if(focusTarget&&!focus.isConnected)$(`#body [data-tab="${focusTarget}"]`)?.focus({preventScroll:true})
    }else if(tab==="logs"&&pre){
      if(pre.textContent!==r.log)pre.textContent=r.log||"Aucun message.";
      pre.scrollTop=follow?pre.scrollHeight:top;
      const links=$("#body .logFiles");
      if(links.childElementCount!==r.logs.length)links.innerHTML=r.logs.map(n=>dl(n,n)).join("");
      const tasks=$("#body .traceRows");
      if(tasks&&tasks.dataset.size!==String(r.steps.length)){
        tasks.innerHTML=traceTable(r);tasks.dataset.size=String(r.steps.length)
      }
    }
  }else renderJob();
  if(active(r.state))timer=setTimeout(refresh,2700)
}
function renderJob(){
  let d=detail,s=selected.spec,stats=d.stats,done=d.state==="completed",busy=active(d.state);
  const shared=d.files.some(f=>f.name==="results/provenance-local.json");
  let tabs={}; if(done)tabs.summary="Synthèse";tabs.progress="Progression";
  if(d.files.some(f=>f.name.endsWith(".svg")))tabs.plots="Figures";
  if(stats?.contrasts.length){tabs.genes="Gènes";tabs.studio="Atelier"}
  if(done&&d.files.some(f=>/^results\/analysis\/(enrichment|gsea)-\d+\.tsv$/.test(f.name)))tabs.functional="Analyse fonctionnelle";
  if(d.files.length)tabs.files="Fichiers";tabs.logs="Journal";
  if(stats?.contrasts.length&&contrast>stats.contrasts.length)restoreContrast(1);
  const keepScroll=window.scrollY,logTop=$("#body pre")?.scrollTop;
  if(!tabs[tab])tab=Object.keys(tabs)[0];
  page.innerHTML=`<div class="row spread context">
    <div class="row">${badge(d.state)}<span title="${job.id}">${revisionLabel(selected)} · ${modes[job.options.mode]} · ${date(job.created)}</span></div>
    ${done?`<div class="row">${dl("results/report.html",shared?"Rapport HTML":"HTML · archive")}${d.files.some(f=>f.name==="results/report.pdf")?dl("results/report.pdf","PDF"):""}${d.private_summary?dl("results/oakley-private.html","Synthèse pseudonymisée"):""}</div>`:busy?'<button id="cancel" class="danger">Annuler le calcul</button>':""}</div>
    ${done?`<small class="reportScope">${shared?"HTML et PDF · identifiants visibles. Vérifiez le texte avant diffusion. Conservez provenance-local.json en privé.":"Rapport archivé · peut contenir des chemins locaux et des identifiants. Vérifiez-le avant partage."}</small>`:""}
    ${job.error?note(job.error,"error"):""}
    ${d.resumable?'<button class="primary" id="resumeRun">Reprendre avec le cache Nextflow</button>':""}
    ${done&&!selected.revision&&stats?.contrasts.length&&["summary","plots"].includes(tab)?`<small>Les figures affichées sont actualisées à partir des tableaux. Les rapports archivés conservent leurs figures d’origine.</small>`:""}
    ${tab!=="progress"&&d.run?.warnings?.length?`<details class="note warn runWarnings"><summary>${num(d.run.warnings.length)} avertissement${d.run.warnings.length>1?"s":""} à examiner avant interprétation</summary>
      <ul>${d.run.warnings.map(x=>`<li>${esc(x)}</li>`).join("")}</ul>
      ${d.files.some(f=>f.name==="results/multiqc_report.html")?dl("results/multiqc_report.html","Rapport MultiQC"):""}
    </details>`:""}
    <div class="tabs">${Object.entries(tabs).map(([v,t])=>`<button data-tab="${v}" aria-pressed="${v===tab}" class="${v===tab?"selected":""}">${esc(t)}</button>`).join("")}</div>
    ${stats?.contrasts.length&&["summary","genes","plots","studio","functional"].includes(tab)?`<div class="row contrastBar"><label for="contrast">Contraste</label><select class="small" id="contrast">${stats.contrasts.map((c,i)=>`<option value="${i+1}" ${contrast===i+1?"selected":""}>${esc(c.label)}</option>`).join("")}</select><small>p ajustée &lt; ${threshold(job.options.alpha)}</small></div>`:""}
    <div id="body"></div>`;
  if($("#contrast"))$("#contrast").onchange=()=>{restoreContrast(+value("contrast"));rememberResults();renderJob()};
  if($("#cancel")){
    $("#cancel").disabled=d.state==="cancelling";
    $("#cancel").onclick=()=>{
      const current=epoch,id=job.id,dialog=$("#cancelDialog");
      $("#keepRun").onclick=()=>dialog.close();
      $("#stopRun").onclick=async()=>{
        dialog.close();
        if(current!==epoch||!active(detail.state))return;
        clearTimeout(timer);refreshId++;$("#cancel").disabled=true;
        try{await api("/api/jobs/"+id+"/cancel",{})}
        finally{if(view==="job"&&current===epoch)await refresh()}
      };
      dialog.showModal()
    }
  }
  let body=$("#body"),c=stats?.contrasts[contrast-1];
  if(tab==="studio")studio.results(body,c);
  if(tab==="functional")functionalPanel(body,job,detail,contrast);
  if(tab==="progress")body.innerHTML=progressPanel(d);
  if(tab==="logs")body.innerHTML=logPanel(d);
  if(busy){if(tab==="logs"&&logTop!=null)$("#body pre").scrollTop=logTop;window.scrollTo(0,keepScroll)}
  if(tab==="summary"){
    if(!d.run?.metrics||!d.run?.samples||!d.run?.versions){
      body.innerHTML=note("Synthèse indisponible. Vérifiez le dossier de résultats et le journal.","warn");return
    }
    const run=d.run, metric=run.metrics,al=metric.align||(run.workflow==="align"?metric:null);
    body.innerHTML=`<div class="stats">${stat("Échantillons",num(Object.keys(run.samples).length))}${stats?stat("Gènes",num(stats.genes)):stat("Fichiers",d.files.length)}
      ${c?stat("Avec p ajustée",num(c.tested))+stat("Hausse ↑",num(c.up))+stat("Baisse ↓",num(c.down)):stat("Tâches",d.steps.length)}</div>
      ${c?`<div class="resultSplit"><div class="panel"><div class="row spread"><h2>Expression différentielle</h2><button class="flat" data-tab="genes">Voir le tableau</button></div>
        <p>${esc(stats.method||"DESeq2")} · ${esc(stats.design)}</p>
        ${table(["Gène","log2FC","p ajustée"],c.top.slice(0,5).map(r=>tr([esc(r.gene_id),fmt(r.log2FoldChange),adjusted(r.padj)])).join(""))}</div>
        <div class="panel"><div class="row spread"><h2>Volcano plot</h2><button data-tab="plots" class="flat">Voir les figures</button></div><p>${esc(c.label)}</p><figure data-figure="volcano-${contrast}"></figure></div></div>`:""}
      ${tabs.functional?`<button class="functionalJump" data-tab="functional">${sym("chart")} Explorer les voies et les gènes ${sym("forward")}</button>`:""}
      ${c?.enrichment?.length?`<div class="panel"><h2>Enrichissement · ${esc(s.collection)}</h2>${table(["Ensemble","Taille","Retenus","p ajustée"],c.enrichment.map(r=>tr([esc(r.term),r.size,r.hits,adjusted(r.padj)])).join(""))}</div>`:""}
      ${extraTables(stats,c,metric)}
      ${al?`<div class="panel"><h2>Alignement STAR</h2>${table(["Échantillon","Unité","Entrées","Uniques","Multiples","Sans alignement"],Object.entries(al).map(([k,a])=>tr([esc(run.samples[k]),a.unit==="pairs"?"paires":"lectures",num(a.input),num(a.unique),num(a.multiple),num(a.unmapped)])).join(""))}</div>`:""}
      <div class="panel"><h2>Échantillons</h2>${table(["Clé","Identifiant",stats?"Comptages":"Lectures après fastp"],Object.entries(run.samples).map(([key,name],i)=>{
        let n=stats?.libraries[i]?.total??metric[key]?.fastp?.after_filtering?.total_reads;
        return tr([esc(key),esc(name),n==null?"—":num(n)])}).join(""))}</div>
      <div class="panel"><h3>Provenance</h3>${s.provenance?note(s.provenance):""}<p>${Object.entries(run.versions).map(([k,v])=>esc(k+" "+v)).join(" · ")}</p><small class="break">${esc(d.path)}</small></div>`
  }

  if(tab==="plots"){
    let charts=[["pca","Analyse en composantes principales","Vue descriptive · log₂(comptages normalisés par DESeq2 + 1), sans ajustement des covariables. Survolez les points pour identifier les échantillons."],["volcano-"+contrast,"Volcano plot","Les points hors seuil peuvent être échantillonnés."],["heatmap","Carte thermique","Comptages normalisés par DESeq2, log₂(x + 1) sans ajustement. Gènes les plus variables, centrés et réduits par ligne. Bleu · faible, rouge · élevé."]];
    body.innerHTML=charts.filter(([k])=>d.files.some(f=>f.name==="results/"+k+".svg")).map(([k,t,p])=>`<div class="panel"><div class="row spread"><h2>${t}</h2>${dl("results/"+k+".svg","SVG")}</div><p>${p}</p><figure data-figure="${k}"></figure></div>`).join("");
  }
  if(tab==="plots"||tab==="summary"){
    document.querySelectorAll("figure").forEach(async el=>{
      const blob=await api(fileUrl(job.id,"results/"+el.dataset.figure+".svg"),null,true);
      const svg=new DOMParser().parseFromString(fitScatter(await blob.text()),"image/svg+xml").documentElement;
      if(svg.localName!=="svg")throw Error("Figure indisponible");
      if(el.closest(".resultSplit"))svg.style.fontSize="17px";
      if(el.isConnected){
        el.replaceChildren(svg);
        if(svg.hasAttribute("data-hits")){
          const info=document.createElement("small");
          info.className="plotCount";
          info.textContent=svg.getAttribute("aria-label");
          el.after(info)
        }
        if(tab==="plots")interactivePlot(el,svg)
      }
    })
  }
  if(tab==="genes")renderGenes(body,c);
  if(tab==="files"){
    body.innerHTML='<section class="panel"><input id="fileFilter" placeholder="Filtrer par nom ou extension…" aria-label="Filtre de fichiers"><div class="files"></div></section>';
    $("#fileFilter").value=fileSearch;
    $("#fileFilter").oninput=event=>{
      fileSearch=$("#fileFilter").value;
      if(event)rememberResults();
      let files=d.files.filter(f=>f.name.toLowerCase().includes(value("fileFilter").toLowerCase()));
      $(".files").innerHTML=table(["Fichier","Taille","Exporter"],files.map(f=>tr([esc(f.name),f.size>1048576?(f.size/1048576).toFixed(1)+" Mio":Math.ceil(f.size/1024)+" Kio",dl(f.name)])).join("")||`<tr><td colspan="3" class="quiet">Aucun fichier trouvé.</td></tr>`)
    };$("#fileFilter").oninput()
  }
}
function adjusted(v){return v==null||v===""||v==="NA"?"—":esc(threshold(v))}
function fmt(v){return v==null||v==="NA"?"—":Number(v).toPrecision(4)}
function renderGenes(body,c){
  const route=`/api/jobs/${job.id}/genes`,study=selected;
  const top=(c.top||[]).map(r=>r.symbol&&r.symbol!=="NA"?r.symbol:r.gene_id);
  const pins=resultState.pins||[];
  const checked=geneChecks.get(contrast)||new Map();
  geneChecks.set(contrast,checked);
  const columns={gene_id:"Gène",symbol:"Symbole",biotype:"Biotype",baseMean:"Moyenne",log2FoldChange:"log2FC",pvalue:"p",padj:"p ajustée"};
  const sortParams=()=>({contrast,sort:geneFilters.sort||"",descending:!!geneFilters.descending});
  body.innerHTML=`<section class="panel">
    <div class="row spread geneSearch">
      <input id="search" type="search" placeholder="Identifiant ou symbole…" aria-label="Recherche de gène">
      <button id="saveMatches" class="primary" disabled>${download} TSV filtré</button>
      ${dl("results/analysis/DEG-"+contrast+".tsv","TSV complet")}
    </div>
    <div class="row geneFilters">
      <label><input id="significantOnly" type="checkbox"> p ajustée &lt; ${threshold(job.options.alpha)}</label>
      <small id="exactHint">${say("Identifiant exact","Exact ID")}</small>
      <button class="flat" id="resetGenes">${say("Réinitialiser les filtres","Reset filters")}</button>
    </div>
    <div class="row geneActions">
      <button id="saveSelection" disabled></button><button class="flat" id="clearSelection">${say("Décocher tout","Clear selection")}</button>
      <small>${say("Sélection conservée entre les pages et les filtres de ce contraste.","Selection includes all pages and filters for this contrast.")}</small>
    </div>
    <div class="row geneSource">${select("geneScope","Sélection pour STRING",{
      checked:say("Lignes cochées","Checked rows"),filter:"Résultats filtrés",top:"Premiers gènes du contraste ("+top.length+")",pins:"Épinglés dans l’atelier ("+pins.length+")"
    },checked.size?"checked":geneSearch||geneFilters.significant?"filter":"top")}
      <button id="stringFromGenes" disabled>Préparer STRING</button>
      <small id="selectionInfo" role="status"></small>
    </div>
    <div id="geneTable" aria-live="polite"></div></section>`;
  const field=$("#search"),scope=$("#geneScope"),send=$("#stringFromGenes"),saveMatches=$("#saveMatches"),box=$("#geneTable");
  const full=body.querySelector("[data-save]");
  full.classList.remove("primary");
  let queryId=0,timer,filtered;
  function selection(){
    const ids={filter:filtered,top,pins,checked:[...checked.values()]}[scope.value];
    $("#saveSelection").innerHTML=download+say(" TSV sélection"," Selected TSV")+" · "+num(checked.size);
    $("#saveSelection").disabled=$("#clearSelection").disabled=!checked.size;
    const all=$("#checkPage"),checks=box.querySelectorAll("[data-index]");
    if(all){
      const count=[...checks].filter(el=>el.checked).length;
      all.indeterminate=count>0&&count<checks.length;all.checked=count===checks.length
    }
    const unique=[...new Set(ids)];
    send.disabled=!ids||unique.length<2||unique.length>100;
    $("#selectionInfo").textContent=(!ids?"Plus de 100":num(unique.length))+
      (unique.length===1?" identifiant":" identifiants")+(send.disabled?" · 2 à 100 requis":" · envoi après confirmation");
    send.onclick=()=>showResources("string",unique.join(" "),study)
  }
  scope.onchange=selection;
  $("#saveSelection").onclick=()=>save("oakley-selected.tsv",route+"/file?"+new URLSearchParams(sortParams()),[...checked.keys()]).catch(e=>toast(e.message));
  $("#clearSelection").onclick=()=>{
    checked.clear();box.querySelectorAll("[data-index]").forEach(el=>el.checked=false);selection()
  };
  const significant=$("#significantOnly");
  significant.checked=!!geneFilters.significant;
  significant.onchange=()=>{geneFilters.significant=significant.checked;offset=0;scope.value="filter";rememberResults();load()};
  $("#resetGenes").onclick=()=>{
    field.value=geneSearch="";offset=0;geneFilters={};significant.checked=false;rememberResults();load()
  };
  function renderTable(data){
    const headers=Object.entries(columns).map(([key,title])=>{
      const active=key===geneFilters.sort;
      const direction=geneFilters.descending?"descending":"ascending";
      return `<th scope="col" aria-sort="${active?direction:"none"}"><button data-sort="${key}">${title} ${active?(geneFilters.descending?"↓":"↑"):"↕"}</button></th>`
    }).join("");
    const rows=data.rows.map((r,i)=>{
      const index=data.indices[i];
      const check=`<input type="checkbox" data-index="${index}" aria-label="${esc(r.gene_id)} · ${index}" ${checked.has(index)?"checked":""}>`;
      return tr([check,esc(r.gene_id),esc(r.symbol||"—"),esc(r.biotype||"—"),fmt(r.baseMean),fmt(r.log2FoldChange),fmt(r.pvalue),adjusted(r.padj)])
    }).join("");
    return `<div class="scroll"><table><thead><tr><th><input type="checkbox" id="checkPage" aria-label="${say("Cocher cette page","Select this page")}"></th>${headers}</tr></thead><tbody>${rows}</tbody></table></div>`
  }
  function bindTable(data){
    function change(input){
      const i=Number(input.dataset.index),r=data.rows[data.indices.indexOf(i)];
      if(input.checked)checked.set(i,r.symbol&&r.symbol!=="NA"?r.symbol:r.gene_id);
      else checked.delete(i);
      scope.value="checked"
    }
    const checks=box.querySelectorAll("[data-index]");
    checks.forEach(el=>el.onchange=()=>{change(el);selection()});
    $("#checkPage").onchange=e=>{
      checks.forEach(el=>{el.checked=e.target.checked;change(el)});selection()
    };
    box.querySelectorAll("[data-sort]").forEach(el=>el.onclick=()=>{
      const key=el.dataset.sort,same=key===geneFilters.sort;
      geneFilters.sort=same&&geneFilters.descending?"":key;
      geneFilters.descending=same&&!!geneFilters.sort;
      offset=0;rememberResults();load(0,key)
    });
    selection()
  }
  function load(delay=0,focusKey=""){
    $("#exactHint").hidden=!geneFilters.exact;
    const stamp=++queryId;
    clearTimeout(timer);
    saveMatches.disabled=true;saveMatches.textContent="TSV filtré";
    filtered=[];selection();
    box.setAttribute("aria-busy","true");box.innerHTML="<p>Recherche des gènes…</p>";
    timer=setTimeout(async()=>{
      const params=new URLSearchParams({...sortParams(),search:field.value.trim(),significant:significant.checked,exact:!!geneFilters.exact});
      if(!box.isConnected)return;
      try{
        const data=await api(`${route}?${params}&offset=${offset}`);
        if(stamp!==queryId||!box.isConnected)return;
        filtered=data.identifiers;selection();
        full.innerHTML=download+" TSV complet · "+num(data.all);
        saveMatches.innerHTML=download+" TSV filtré · "+num(data.total);
        saveMatches.disabled=!data.total;
        saveMatches.onclick=()=>save("oakley-genes.tsv",route+"/file?"+params).catch(e=>toast(e.message));
        box.innerHTML=`<div class="row spread section"><small>${num(data.total)} résultat${data.total===1?"":"s"} · ${data.total?offset+1:0} à ${offset+data.rows.length}</small><div class="tools"><button id="prev" aria-label="Page précédente" ${offset===0?"disabled":""}>←</button><button id="next" aria-label="Page suivante" ${offset+50>=data.total?"disabled":""}>→</button></div></div>`+
          (data.total?renderTable(data):note("Aucun gène trouvé. Effacez la recherche ou vérifiez l’identifiant."));
        if(data.rows.length)bindTable(data);
        if(focusKey)box.querySelector(`[data-sort="${focusKey}"]`)?.focus({preventScroll:true});
        $("#prev").onclick=()=>{offset-=50;rememberResults();load()};
        $("#next").onclick=()=>{offset+=50;rememberResults();load()}
      }catch(e){
        if(stamp===queryId&&box.isConnected)box.innerHTML=note(e.message,"warn")
      }finally{if(stamp===queryId)box.setAttribute("aria-busy","false")}
    },delay)
  }
  field.value=geneSearch;
  field.oninput=()=>{
    geneSearch=field.value;geneFilters.exact=false;offset=0;scope.value="filter";rememberResults();load(160)
  };
  load()
}
document.addEventListener("click",async ev=>{
  let el=ev.target.closest("button,[data-study],[data-job]");if(!el)return;
  let d=el.dataset;
  try{
    if(el.id==="back"){
      if(view==="form"&&$("#editInputs")){$("#editInputs").click();return}
      if(view==="job"&&origin==="history")await library(true,"",true);
      else if(view==="job")study(selected.id,"results");
      else if(view==="form"&&previousStudy)study(previousStudy);
      else if(origin==="resources")await showResources();
      else if(["help","examples"].includes(origin))showInfo(origin);
      else await library(origin==="history",filter,true)
    }
    if(el.id==="resumeRun"){
      el.disabled=true;
      try{
        const {id}=await api("/api/jobs/"+job.id+"/resume",{});
        monitor.track(id);if(el.isConnected)await openJob(id)
      }finally{el.disabled=false}
    }
    if(el.id==="new")newStudy();
    if(d.project)await library(false,d.project);
    if(d.nav==="preferences"){await showSettings();return}
    if(d.nav==="workflows"){await nativeFiles.open();return}
    if(d.nav==="resources"){await showResources();return}
    if(d.nav){if(["examples","help"].includes(d.nav))showInfo(d.nav);else await library(d.nav==="history")}
    if(d.study){
      const current=epoch,data=await api("/api/home");
      if(current===epoch){home=data;study(d.study)}
    }
    if(d.demo)newStudy(await api("/api/demo?public="+(d.demo==="public")+"&extended="+(d.demo==="extended")));
    if(d.pick){
      const pickerEpoch=epoch;
      if(!bridge){toast("Saisissez le chemin absolu dans le champ.");return}
      let p=await bridge.postMessage({action:"pick",folder:d.folder});
      if(p&&epoch===pickerEpoch){$("#"+d.pick).value=p;$("#"+d.pick).dispatchEvent(new Event("input",{bubbles:true}))}
    }
    if(el.id==="jumpStage")$(`.runStage[data-stage="${d.stage}"]`)?.scrollIntoView({block:"center"});
    if(d.job)await openJob(d.job,d.plot!==undefined,!!el.closest("#jobNotice"));
    if(d.tab){tab=d.tab;rememberResults();renderJob();window.scrollTo(0,0);$(`.tabs [data-tab="${tab}"]`)?.focus({preventScroll:true})}
    if(d.save)await save(d.save)
  }catch(e){toast(e.message||e)}
});
document.addEventListener("keydown",ev=>{
  if(ev.key==="Enter"&&ev.target.matches("tr[data-job]"))ev.target.click();
  const search=$("#query")||$("#search")||$("#fileFilter");
  if(ev.key==="Escape"){
    if(narrow.matches&&!$("#rail").hidden){menu(false);$("#menu").focus()}
    else if(search&&ev.target===search){search.value="";search.dispatchEvent(new Event("input"))}
  }
  if(!home||!(ev.metaKey||ev.ctrlKey))return;
  if(ev.key==="\\"){ev.preventDefault();$("#menu").click()}
  if(ev.key.toLowerCase()==="f"&&search){ev.preventDefault();search.focus();search.select()}
  if(ev.key.toLowerCase()==="n"&&view!=="form"){ev.preventDefault();newStudy()}
});
window.addEventListener("unhandledrejection",e=>toast(e.reason?.message||"Erreur du service local"));
async function openLibrary(){
  $("#new").disabled=true;
  $("#help").disabled=true;
  try{
    await drafts.load();
    await library();
    monitor.start();
    $("#new").disabled=false;
    $("#help").disabled=false
  }catch(e){
    page.setAttribute("aria-busy","false");
    if(e.session){
      page.innerHTML=note(say("Session expirée. Fermez cet onglet puis relancez Oakley depuis le lanceur local pour retrouver votre bibliothèque.","Session expired. Close this tab and reopen Oakley from the local launcher to access your library."),"warn");
      return
    }
    page.innerHTML=note("Ouverture de la bibliothèque impossible. "+e.message,"warn")+
      '<button id="retryLibrary">Réessayer</button>';
    $("#retryLibrary").onclick=()=>{$("#retryLibrary").disabled=true;openLibrary()}
  }
}
window.addEventListener("DOMContentLoaded",openLibrary);
