"use strict";

// Window navigation. On a narrow window the rail becomes a dismissible drawer.
const narrow=matchMedia("(max-width: 1000px)");
let railVisible=true;
$("#menu").innerHTML=icon("M4 3h16a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1ZM9 3v18");
$("#clone").insertAdjacentHTML("afterbegin",sym("copy"));
function menu(open){
  if(!narrow.matches)railVisible=open;
  $("#rail").hidden=!open;
  $("#shade").hidden=!(open&&narrow.matches);
  $("main").inert=open&&narrow.matches;
  document.body.classList.toggle("railHidden",!open);
  const title=(open?"Masquer":"Afficher")+" la navigation";
  $("#menu").setAttribute("aria-expanded",String(open));
  $("#menu").setAttribute("aria-label",title);
  $("#menu").title=title+" (⌘ \\)";
}
$("#menu").onclick=()=>{
  menu($("#rail").hidden);
  if(narrow.matches&&!$("#rail").hidden)$("#nav button")?.focus()
};
$("#shade").onclick=()=>{menu(false);$("#menu").focus()};
narrow.addEventListener("change",()=>menu(!narrow.matches&&railVisible));
menu(!narrow.matches);

const sections={data:"Données",plan:"Plan expérimental",pipeline:"Pipeline",results:"Résultats"};
const contrasts=s=>s.contrasts.map(c=>c.case+" vs "+c.control).join(" · ")||"Sans contraste";
function renderWorkspaceTabs(section){
  const nav=$("#workspaceTabs");
  nav.hidden=false;
  nav.setAttribute("role","tablist");
  nav.setAttribute("aria-label","Expérience");
  nav.innerHTML=Object.entries(sections).map(([id,title])=>
    `<button type="button" role="tab" id="section-${id}" data-section="${id}"
       aria-controls="${view==="job"?"page":"pane-"+id}" aria-selected="${id===section}"
       tabindex="${id===section?0:-1}">${title}</button>`).join("");
  nav.onclick=e=>{
    const button=e.target.closest("[data-section]");
    if(!button)return;
    const id=button.dataset.section;
    if(view==="job")study(selected.id,id);
    else displaySection(id);
    $("#section-"+id)?.focus({preventScroll:true})
  };
  nav.onkeydown=e=>{
    const keys=Object.keys(sections), index=keys.indexOf(e.target.dataset.section);
    const next={ArrowLeft:(index+keys.length-1)%keys.length,ArrowRight:(index+1)%keys.length,Home:0,End:keys.length-1}[e.key];
    if(next===undefined)return;
    e.preventDefault();
    $("#section-"+keys[next]).click()
  };
}
function displaySection(section){
  for(const button of $("#workspaceTabs").children){
    const current=button.dataset.section===section;
    button.setAttribute("aria-selected",String(current));
    button.tabIndex=current?0:-1;
    $("#pane-"+button.dataset.section).hidden=!current
  }
  document.body.dataset.section=section;
  window.scrollTo(0,0);
  if(section==="pipeline")revealStep()
}
function revealStep(){
  const canvas=$(".flowCanvas"),node=$('#advice [aria-pressed="true"]');
  if(!node||!canvas.clientHeight)return;
  const top=canvas.scrollTop+$(".flowToolbar").offsetHeight;
  if(node.offsetTop<top+8||node.offsetTop+node.offsetHeight>canvas.scrollTop+canvas.clientHeight-8){
    canvas.scrollTop=node.offsetTop-(canvas.clientHeight-node.offsetHeight-$(".flowToolbar").offsetHeight)/2
  }
}
window.addEventListener("resize",revealStep);
function fields(rows){
  return `<dl class="fieldList">${rows.filter(([,v])=>v!==""&&v!=null).map(([k,v])=>
    `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>`
}
function studyData(item){
  const s=item.spec, a=s.analysis||{};
  return `<section class="panel"><div class="row spread"><h2>Fichiers de l’expérience</h2>${fileIcon(s.source)}</div>
    ${fields([["Point de départ",sources[s.source]],["Organisme",s.organism],
      ["Métadonnées",s.samples_csv],["Alignement",s.bam_dir],["Comptages",s.matrix],
      ["Génome",s.fasta],["Version du génome",s.genome_version],["Annotation",s.annotation],
      ["Version de l’annotation",s.annotation_version],["Transcrits",a.transcriptome],
      ["Correspondance des gènes",a.gene_map],["Comptages par exon",a.exon_table],
      ["Ensembles de gènes",s.gmt],["Collection",s.collection],["Provenance",s.provenance]])}
    </section>
    ${s.source==="fastq"?'<details class="panel" id="readPaths" hidden></details>':""}
    <details class="panel"><summary>Configuration complète</summary><pre>${esc(JSON.stringify(s,null,2))}</pre></details>
    ${item.parent_id?`<button class="flat" data-study="${item.parent_id}">${sym("back")}Ouvrir la version d’origine · ${revisionLabel(byId(item.parent_id))}</button>`:""}`
}
function studyPlan(s){
  const a=s.analysis||{};
  return `<section class="panel"><h2>Comparaisons et modèle</h2>
    ${fields([["Contrastes",contrasts(s)],["Méthode",s.contrasts.length?(a.method||"DESeq2"):""],
       ["Effet du lot",s.contrasts.length?(s.batch?"Inclus":"Non inclus"):""],
       ["Facteurs",a.factors?.join(", ")],["Variables numériques",a.numeric?.join(", ")],
       ["Interaction",a.interaction?`Groupe × ${a.interaction} au niveau ${a.level}`:""]])}
    </section><section class="panel" id="samplePlan" aria-live="polite">Chargement des échantillons…</section>`
}
async function loadPlan(item){
  const target=$("#samplePlan"), subtitle=$("#subtitle");
  try{
    const {samples,run}=await api(`/api/studies/${item.id}/samples`);
    if(!target.isConnected)return;
    if(!samples.length){
      target.textContent="Aucun plan enregistré pour cette archive. Créez une version pour vérifier les fichiers actuels.";
      return
    }
    const reads=$("#readPaths");
    if(reads&&samples.some(s=>s.fastq_r1)){
      const paired=samples.some(s=>s.fastq_r2);
      reads.innerHTML=`<summary>Fichiers FASTQ par échantillon</summary>
        <p>${run?"Chemins de la dernière exécution terminée.":"Chemins enregistrés à la validation."}</p>`+
        table(["Échantillon","Lecture 1",...(paired?["Lecture 2"]:[])],
          samples.map(s=>tr([s.sample_id,s.fastq_r1,...(paired?[s.fastq_r2]:[])].map(v=>esc(v??"—")))).join(""));
      reads.hidden=false
    }
    const groups=new Set(samples.map(s=>s.group));
    const total=`${num(samples.length)} échantillon${samples.length>1?"s":""} · ${num(groups.size)} groupe${groups.size>1?"s":""}`;
    subtitle.textContent=`${total} · ${contrasts(item.spec)} · ${revisionLabel(item)}`;
    const columns={sample_id:"Échantillon",group:"Groupe",replicate:"Réplicat",batch:"Lot",
                   tissue:"Tissu",dose:"Dose",duration:"Durée"};
    const extra=new Set(samples.flatMap(s=>Object.keys(s.covariates||{})));
    const names=Object.keys(columns).filter(k=>samples.some(s=>s[k]!=null));
    target.innerHTML=`<h2>${total}</h2><p>${run?"Plan de la dernière exécution terminée · "+date(home.jobs.find(j=>j.id===run)?.created):"Plan enregistré lors de la validation de cette version."}</p>${
      table([...names.map(k=>columns[k]),...[...extra].map(k=>"cov_"+k)],samples.map(s=>
        tr([...names.map(k=>s[k]),...[...extra].map(k=>s.covariates?.[k])].map(v=>esc(v??"—")))).join(""))}`
  }catch(e){if(target.isConnected)target.textContent=e.message}
}
function studyResults(runs){
  if(!runs.length)return `<section class="panel emptyResults"><h2>Aucune exécution</h2>
    <p>Choisissez l’étape finale et les paramètres dans Pipeline.</p>
    <button class="primary" id="toPipeline">Configurer le pipeline ${sym("forward")}</button></section>`;
  const recent=runs[0];
  return `<section class="panel lastRun row spread"><div><div class="row"><h2>Dernière exécution</h2>${badge(recent.status)}</div>
     <p>${modes[recent.options.mode]} · ${date(recent.created)}</p></div>${previewLink(recent)}</section>
     ${runs.length>1?'<section class="panel"><h2>Exécutions précédentes</h2>'+jobTable(runs.slice(1))+'</section>':""}`
}
function study(id,section){
  const item=selected=byId(id), s=item.spec, runs=jobsFor(id);
  section=section||(item.revision?"pipeline":"results");
  switchTo("study",s.name);
  $("#subtitle").hidden=false;
  $("#subtitle").textContent=`${s.organism} · ${contrasts(s)} · ${revisionLabel(item)}`;
  $("#clone").onclick=()=>newStudy(s,true);
  renderWorkspaceTabs(section);
  const panels={data:studyData(item),plan:studyPlan(s),pipeline:"",results:studyResults(runs)};
  page.innerHTML=Object.entries(panels).map(([key,body])=>
    `<section id="pane-${key}" role="tabpanel" aria-labelledby="section-${key}" tabindex="0" hidden>${body}</section>`).join("");
  if($("#toPipeline"))$("#toPipeline").onclick=()=>$("#section-pipeline").click();
  displaySection(section);
  mountPipeline(item,runs[0]?.options||{});
  loadPlan(item)
}

// The preview describes existing runner options. It never schedules a calculation.
function routeSteps(s,mode,clean){
  const a=s.analysis||{},raw=s.source==="fastq",salmon=raw&&a.quantifier==="Salmon"&&!["qc","align"].includes(mode);
  const steps=[];
  const add=(id,title,tool,from,to,help,glyph="chart")=>steps.push({id,title,tool,from,to,help,glyph});
  const source={fastq:"Lectures brutes",matrix:"Comptages bruts",bam:"Alignements Oakley"}[s.source];
  const file={fastq:"FASTQ",matrix:"counts.tsv",bam:"BAM + BAI"}[s.source];
  add("data",source,file,"Données locales",file,"Retrouvez les chemins et les métadonnées dans Données et Plan expérimental.",s.source);
  if(raw&&(mode!=="align"||clean)){
    add("qc","Contrôle qualité",clean?"FastQC · fastp · FastQC · MultiQC":"FastQC · MultiQC",
        "FASTQ",clean?"FASTQ nettoyés et rapport MultiQC":"Rapport MultiQC",
        "FastQC examine les lectures. Avec fastp, le contrôle est répété après nettoyage. MultiQC rassemble les rapports.","qc")
  }
  if(raw&&mode!=="qc"&&!salmon){
    add("align","Alignement","STAR · Samtools",clean?"FASTQ nettoyés et référence":"FASTQ et référence",
        "BAM triés et index BAI","STAR positionne les lectures sur le génome. Samtools trie et indexe les alignements.","bam")
  }
  if(!["qc","align"].includes(mode)&&s.source!=="matrix"){
    if(salmon)add("counts","Quantification","Salmon · tximport","FASTQ, transcrits et GTF","quant.sf et txi.rds",
      "Salmon estime les abondances par transcrit. tximport les agrège pour l’analyse par gène.","matrix");
    else add("counts","Comptage par gène","featureCounts","BAM et GTF","counts.tsv",
      "Les lectures ou fragments sont attribués aux exons regroupés par gène.","matrix")
  }
  if(["explore","de"].includes(mode)){
    const matrix=salmon?"txi.rds":"counts.tsv";
    add("explore","Exploration","PCA · Carte thermique",matrix,"pca.tsv et heatmap.tsv",
        "Les profils normalisés permettent de comparer les échantillons. Le modèle différentiel utilise les données de quantification.","explore");
    if(a.wgcna)add("network","Coexpression","WGCNA","Profils transformés","modules.tsv et coexpression.tsv",
      "Les gènes aux profils similaires sont regroupés en modules.","network");
    if(mode==="de"){
      add("de","Expression différentielle",a.method||"DESeq2",matrix+" et plan","DEG-1.tsv et suivants",
        "Le modèle teste chaque contraste. Une valeur positive du log2FC indique une expression plus élevée dans le groupe étudié.");
      if(s.gmt)add("sets","Enrichissement",a.gsea?"Surreprésentation · GSEA":"Surreprésentation",
        "Gènes testés et GMT",a.gsea?"enrichment-1.tsv et gsea-1.tsv":"enrichment-1.tsv",
        "La surreprésentation utilise les gènes significatifs. GSEA utilise les statistiques classées.","network");
      if(a.splicing)add("splice","Usage des exons","limma diffSplice","Comptages par exon",
        "splice-genes-1.tsv et splice-exons-1.tsv","Le test compare les variations de chaque exon à celles du gène.","bam")
    }
  }
  add("report","Rapport",a.pdf===false?"HTML":"HTML · PDF si disponible","Résultats et paramètres",
      a.pdf===false?"report.html":"report.html et PDF si disponible",
      "Le rapport rassemble les résultats, les avertissements et les versions utilisées.","document");
  return steps
}
function mountPipeline(item,options){
  const s=item.spec, raw=s.source==="fastq", archived=!item.revision;
  const allowed=Object.fromEntries(Object.entries(modes).filter(([id])=>{
    if(id==="de"&&!s.contrasts.length)return false;
    if(raw)return ["qc","align"].includes(id)||/\.gtf(\.gz)?$/i.test(s.annotation);
    return ["explore","de"].includes(id)||(id==="counts"&&s.source==="bam")
  }));
  const root=$("#pane-pipeline");
  root.innerHTML=`<div class="pipelineLayout">
    <div class="flowCanvas">
      <div class="flowToolbar">${select("mode","Étape finale",allowed,options.mode)}
        <button id="toggleInspector" aria-label="Paramètres de l’étape" aria-controls="inspector" title="Paramètres de l’étape" aria-expanded="true">${sym("settings")}<span>Paramètres</span></button>
      </div>
      <div id="advice" aria-label="Étapes du pipeline"></div>
    </div>
    <section id="inspector" aria-label="Paramètres de l’étape">
      <div class="row spread"><h2 id="stepTitle"></h2><button class="flat" id="closeInspector" aria-label="Fermer les paramètres">${sym("close")}</button></div>
      <div id="stepTool"></div>
      <fieldset ${archived?"disabled":""}>
        <div id="alphaBox">${input("alpha","Seuil de p ajustée",options.alpha??0.05,'type="number" step="any" min="0" max="1"')}</div>
        <div id="overhangBox">${input("overhang","Bases par côté de jonction · STAR",options.overhang??(s.organism==="Fictif"?59:100),'type="number" min="1" max="10000"')}</div>
        <div id="strandBox">${select("strand","Orientation de la librairie",{"0":"Non orientée","1":"Directe","2":"Inverse"},options.strand??0)}</div>
        <div id="fastpBox">${check("fastp","Nettoyer avec fastp",options.preprocess??false)}
          <div id="lenBox">${input("minlen","Longueur minimale en bases",options.min_length??15,'type="number" min="1" max="10000"')}</div>
        </div>
      </fieldset>
      <div id="stepDetails"></div>
    </section>
  </div>
  <div class="runFooter">
    <div id="launchIssue" role="alert"></div>
    <div class="row spread">
      <div class="row stepNav">
        <button id="prevStep" aria-label="Étape précédente">${sym("back")}</button>
        <span id="position" aria-live="polite"></span>
        <button id="nextStep" aria-label="Étape suivante">${sym("back")}</button>
      </div>
      <small>${archived?"Archive en lecture seule. Créez une version pour relancer.":"Exécution locale · Nextflow"}</small>
      ${archived?'<button id="revise" class="primary">Vérifier dans une nouvelle version</button>':`<button class="primary" id="start">${sym("run")}Lancer l’analyse</button>`}
    </div>
  </div>`;
  if(archived){
    $("#revise").onclick=()=>$("#clone").click();
    $("#mode").disabled=true
  }
  const compact=matchMedia("(max-width: 700px)");
  let steps=[],current="";
  function inspector(open){
    $("#inspector").hidden=!open;
    $(".pipelineLayout").classList.toggle("noInspector",!open);
    $("#toggleInspector").setAttribute("aria-expanded",String(open))
  }
  function showStep(step){
    current=step.id;
    const index=steps.indexOf(step);
    $("#position").textContent=`Étape ${index+1} sur ${steps.length}`;
    $("#prevStep").disabled=index===0;
    $("#nextStep").disabled=index===steps.length-1;
    for(const node of $("#advice").children)node.setAttribute("aria-pressed",String(node.dataset.step===current));
    $("#stepTitle").textContent=step.title;
    $("#stepTool").innerHTML=fields([["Méthode",step.tool],
      ["Contrastes",current==="de"?contrasts(s):""],["Lot",current==="de"?(s.batch?"Inclus":"Non inclus"):""]]);
    $("#alphaBox").hidden=current!=="de";
    $("#strandBox").hidden=current!=="counts"||s.analysis?.quantifier==="Salmon";
    $("#overhangBox").hidden=current!=="align";
    $("#fastpBox").hidden=!raw||!(current==="qc"||current==="data"||current==="align"&&value("mode")==="align");
    $("#lenBox").hidden=!$("#fastp").checked;
    $("#stepDetails").innerHTML=fields([["Entrée",step.from],["Sortie",step.to]])+
      `<details><summary>Comprendre cette étape</summary><p>${esc(step.help)}</p></details>`;
    $("#inspector").scrollTop=0;
    revealStep()
  }
  function update(preferred=value("mode")){
    steps=routeSteps(s,value("mode"),$("#fastp").checked);
    const step=steps.find(x=>x.id===preferred)||steps[0];
    $("#advice").innerHTML=steps.map(x=>`<button class="flowStep" data-step="${x.id}">${sym(x.glyph)}
      <span><strong>${x.title}</strong><small>${esc(x.tool)}</small></span>${sym("forward")}</button>`).join("");
    showStep(step);
  }
  function move(delta){
    const index=steps.findIndex(x=>x.id===current);
    if(steps[index+delta])showStep(steps[index+delta])
  }
  $("#prevStep").onclick=()=>move(-1);
  $("#nextStep").onclick=()=>move(1);
  $("#advice").onclick=e=>{
    const button=e.target.closest("[data-step]");
    if(!button)return;
    showStep(steps.find(x=>x.id===button.dataset.step));
    inspector(true);
    if(compact.matches)$("#closeInspector").focus()
  };
  $("#toggleInspector").onclick=()=>{
    inspector($("#inspector").hidden);
    if(!$("#inspector").hidden&&compact.matches)$("#closeInspector").focus()
  };
  root.onkeydown=e=>{
    if(e.key==="Escape"&&!$("#inspector").hidden)$("#closeInspector").click()
  };
  $("#closeInspector").onclick=()=>{inspector(false);$("#toggleInspector").focus()};
  root.oninput=()=>$("#launchIssue").replaceChildren();
  $("#mode").onchange=()=>update();
  $("#fastp").onchange=()=>update(current);
  update();
  inspector(!compact.matches);
  if(archived)return;
  $("#start").onclick=async()=>{
    const button=$("#start"),mode=value("mode");
    const has=id=>steps.some(x=>x.id===id);
    const payload={mode,preprocess:raw&&$("#fastp").checked};
    if(has("align"))payload.overhang=+value("overhang");
    if(has("counts")&&s.analysis?.quantifier!=="Salmon")payload.strand=+value("strand");
    if(payload.preprocess)payload.min_length=+value("minlen");
    if(has("de"))payload.alpha=+value("alpha");
    const problem=[
      ["de","alpha",has("de")&&!(payload.alpha>0&&payload.alpha<1),"Le seuil doit être compris strictement entre 0 et 1."],
      ["align","overhang",has("align")&&(!$("#overhang").checkValidity()||!payload.overhang),"Vérifiez le nombre de bases pour STAR."],
      ["qc","minlen",payload.preprocess&&(!$("#minlen").checkValidity()||!payload.min_length),"Vérifiez la longueur minimale des lectures."]
    ].find(x=>x[2]);
    if(problem){
      showStep(steps.find(x=>x.id===problem[0]));inspector(true);
      $("#launchIssue").innerHTML=note(problem[3],"warn");$("#"+problem[1]).focus();return
    }
    button.disabled=true;
    $("#launchIssue").replaceChildren();
    try{
      const result=await api(`/api/studies/${item.id}/launch`,payload);
      if(button.isConnected)await openJob(result.id)
    }catch(e){
      if(button.isConnected)$("#launchIssue").innerHTML=note(e.message,"warn")
    }finally{button.disabled=false}
  }
}
