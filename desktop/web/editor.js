"use strict";

function mountPipeline(item,options){
  const s=item.spec, raw=s.source==="fastq", archived=!item.revision;
  const allowed=Object.fromEntries(Object.entries(modes).filter(([id])=>{
    if(id==="de"&&!s.contrasts.length)return false;
    if(raw)return ["qc","align"].includes(id)||/\.gtf(\.gz)?$/i.test(s.annotation);
    return ["explore","de"].includes(id)||(id==="counts"&&s.source==="bam")
  }));
  const root=$("#pane-pipeline"),base=s.analysis||{};
  const methods={DESeq2:"DESeq2",edgeR:"edgeR","limma-voom":"limma-voom"};
  const quantifiers={featureCounts:"STAR + featureCounts",Salmon:"Salmon + tximport"};
  if(!base.transcriptome)delete quantifiers.Salmon;
  root.innerHTML=`${archived?"":`<div id="pipelineDrop" class="planDrop">
    <span>${sym("layers")} JSON · Nextflow · Snakemake</span>
    <button type="button" id="importPipeline">Importer</button>
    <small role="status"></small></div>`}<div class="pipelineLayout">
    <div class="flowCanvas">
      <div class="flowToolbar">${select("mode","Étape finale",allowed,options.mode)}
        ${archived?"":`<button id="addStep">${sym("plus")}Ajouter</button>
        <button id="templates">${sym("layers")}Modèles</button>`}
        <button id="toggleInspector" aria-label="Paramètres de l’étape" aria-controls="inspector" title="Paramètres de l’étape" aria-expanded="true">${sym("settings")}</button>
      </div>
      <div id="advice" aria-label="Étapes du pipeline"></div>
    </div>
    <section id="inspector" aria-label="Paramètres de l’étape">
      <div class="row spread"><h2 id="stepTitle"></h2><button class="flat" id="closeInspector" aria-label="Fermer les paramètres">${sym("close")}</button></div>
      <div id="stepActions" class="row"></div>
      <div id="stepTool"></div>
      <fieldset ${archived?"disabled":""}>
        <div id="methodBox">${select("runMethod","Méthode",methods,base.method)}</div>
        <div id="quantBox">${select("runQuant","Quantification",quantifiers,base.quantifier)}</div>
        <div id="setsBox">${check("runGsea","Ajouter GSEA",base.gsea)}${check("runSymbols","Utiliser les symboles annotés",base.symbols)}</div>
        <div id="powerBox">${input("runPower","Puissance WGCNA",base.power??6,'type="number" min="1" max="30"')}</div>
        <div id="pdfBox">${check("runPdf","Générer aussi le PDF",base.pdf!==false)}</div>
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
  <dialog id="pipelineDialog" aria-labelledby="dialogTitle"></dialog>
  <div class="runFooter">
    <div id="launchIssue" role="alert"></div>
    <div class="row spread">
      <div class="row stepNav">
        <button id="prevStep" aria-label="Étape précédente">${sym("back")}</button>
        <span id="position" aria-live="polite"></span>
        <button id="nextStep" aria-label="Étape suivante">${sym("back")}</button>
      </div>
      <small id="editorState">${archived?"Archive en lecture seule. Créez une version pour relancer.":"Exécution locale · Nextflow"}</small>
      ${archived?'<button id="revise" class="primary">Vérifier dans une nouvelle version</button>':`<button id="verifyPlan">${sym("qc")} Vérifier le plan</button><button class="primary" id="start">${sym("run")}Lancer l’analyse</button>`}
    </div>
  </div>`;
  if(archived){
    $("#revise").onclick=()=>$("#clone").click();
    $("#mode").disabled=true
  }
  const compact=matchMedia("(max-width: 700px)");
  const dialog=$("#pipelineDialog");
  // Expression and its per-contrast analyses move together in the R task.
  const groups=[["explore","network","de"],["sets","splice"]];
  let order,enabled,current,steps=[],dragged,revision=0;
  const has=id=>steps.some(x=>x.id===id);
  const mode=()=>value("mode");
  const salmon=()=>raw&&value("runQuant")==="Salmon"&&!["align","qc"].includes(mode());
  const changed=()=>{
    revision++;$("#launchIssue").replaceChildren();
    $("#pipelineDrop [role=status]")?.replaceChildren()
  };
  function restore(settings){
    const p=settings.pipeline,ids=p?.steps||[];
    $("#mode").value=allowed[settings.mode]?settings.mode:Object.keys(allowed)[0];
    const defaults={alpha:0.05,overhang:s.organism==="Fictif"?59:100,min_length:15,strand:0};
    for(const [key,id] of Object.entries({alpha:"alpha",overhang:"overhang",min_length:"minlen",strand:"strand"}))
      $("#"+id).value=settings[key]??defaults[key];
    $("#fastp").checked=!!settings.preprocess;
    $("#runQuant").value=p?.quantifier||base.quantifier||"featureCounts";
    $("#runMethod").value=p?.method||base.method||"DESeq2";
    $("#runPower").value=p?.power??base.power??6;
    $("#runGsea").checked=p?.gsea??!!base.gsea;
    $("#runSymbols").checked=p?.symbols??!!base.symbols;
    $("#runPdf").checked=p?.pdf??(base.pdf!==false);
    enabled=new Set(p?ids:["explore",base.wgcna?"network":"",s.gmt?"sets":"",base.splicing?"splice":""]);
    order=groups.map(group=>[...ids.filter(id=>group.includes(id)),...group.filter(id=>!ids.includes(id))]);
    update()
  }
  function inspector(open){
    $("#inspector").hidden=!open;
    $(".pipelineLayout").classList.toggle("noInspector",!open);
    $("#toggleInspector").setAttribute("aria-expanded",String(open))
  }
  function movable(id){
    const group=order.find(g=>g.includes(id));
    return group?group.filter(has):[]
  }
  function removal(id){
    if(id==="de")return ["Retirer l’analyse différentielle et ses modules","explore"];
    if(id==="explore"&&mode()==="explore"&&s.source!=="matrix")return ["Arrêter au comptage","counts"];
    if(id==="counts"&&mode()==="counts"&&raw)return ["Retirer la quantification",salmon()?"qc":"align"];
    if(id==="align"&&mode()==="align")return ["Arrêter au contrôle qualité","qc"];
    if(["network","sets","splice"].includes(id)||id==="explore"&&mode()==="de")return ["Retirer l’étape",null]
  }
  function showStep(step){
    current=step.id;
    const index=steps.indexOf(step);
    $("#position").textContent=`Étape ${index+1} sur ${steps.length}`;
    $("#prevStep").disabled=index===0;
    $("#nextStep").disabled=index===steps.length-1;
    for(const node of $("#advice").children)node.setAttribute("aria-pressed",String(node.dataset.step===current));
    $("#stepTitle").textContent=step.title;
    const group=movable(current),pos=group.indexOf(current),remove=removal(current);
    $("#stepActions").innerHTML=archived?"":(group.length>1?`<button data-shift="-1" ${pos===0?"disabled":""} aria-label="Monter l’étape" title="Monter l’étape">↑</button>
      <button data-shift="1" ${pos===group.length-1?"disabled":""} aria-label="Descendre l’étape" title="Descendre l’étape">↓</button>`:"")+
      (remove?`<button class="danger" id="removeStep" title="${remove[0]}">${sym("close")}Retirer</button>`:"");
    $("#stepTool").innerHTML=fields([["Méthode",current==="de"&&!archived?"":step.tool],
      ["Contrastes",current==="de"?contrasts(s):""],["Lot",current==="de"?(s.batch?"Inclus":"Non inclus"):""],
      ["Collection",current==="sets"?s.collection:""]]);
    $("#methodBox").hidden=current!=="de"||archived;
    $("#quantBox").hidden=!raw||current!=="counts"||archived;
    $("#setsBox").hidden=current!=="sets";
    $("#powerBox").hidden=current!=="network";
    $("#pdfBox").hidden=current!=="report";
    $("#alphaBox").hidden=current!=="de";
    $("#strandBox").hidden=current!=="counts"||salmon();
    $("#overhangBox").hidden=current!=="align";
    $("#fastpBox").hidden=!raw||!(current==="qc"||current==="data"||current==="align"&&mode()==="align");
    $("#lenBox").hidden=!$("#fastp").checked;
    $("#stepDetails").innerHTML=fields([["Entrée",step.from],["Sortie",step.to]])+
      `<details><summary>Comprendre cette étape</summary><p>${esc(step.help)}</p></details>`;
    $("#inspector").scrollTop=0;
    revealStep()
  }
  function update(preferred=mode()){
    changed();
    if(salmon())$("#runMethod").value="DESeq2";
    $("#runMethod").disabled=salmon()||archived;
    const analysis={...base,method:value("runMethod"),quantifier:value("runQuant"),wgcna:enabled.has("network"),
      gsea:$("#runGsea").checked,splicing:enabled.has("splice"),pdf:$("#runPdf").checked};
    const route=routeSteps({...s,analysis,gmt:enabled.has("sets")?s.gmt:""},mode(),$("#fastp").checked);
    const sequence=order[0].flatMap(id=>id==="de"?["de",...order[1]]:[id]);
    const rank=id=>id==="report"?100:sequence.indexOf(id);
    steps=route.filter(x=>x.id!=="explore"||mode()==="explore"||enabled.has("explore"))
      .sort((a,b)=>rank(a.id)-rank(b.id));
    $("#advice").innerHTML=steps.map(x=>{
      const canMove=!archived&&movable(x.id).length>1;
      return `<button class="flowStep" data-step="${x.id}" draggable="${canMove}">
        ${sym(x.glyph)}<span><strong>${esc(x.title)}</strong><small>${esc(x.tool)}</small></span>
        ${canMove?icon("M9 6h.1M15 6h.1M9 12h.1M15 12h.1M9 18h.1M15 18h.1"):sym("forward")}</button>`
    }).join("");
    showStep(steps.find(x=>x.id===preferred)||steps.find(x=>x.id===mode())||steps[0])
  }
  function move(delta){
    const index=steps.findIndex(x=>x.id===current);
    if(steps[index+delta])showStep(steps[index+delta])
  }
  $("#prevStep").onclick=()=>move(-1);
  $("#nextStep").onclick=()=>move(1);
  const canvas=$("#advice");
  canvas.onclick=e=>{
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
    if(e.key==="Escape"&&!dialog.open&&!$("#inspector").hidden)$("#closeInspector").click()
  };
  $("#closeInspector").onclick=()=>{inspector(false);$("#toggleInspector").focus()};
  restore(options);
  inspector(!compact.matches);
  if(archived)return;

  const state=$("#editorState"),draftKey="pipeline:"+item.id;
  const draft=drafts.get(draftKey);
  const controls=[...root.querySelectorAll("input[id],select[id]")];
  if(draft){
    for(const input of controls){
      const v=draft.fields[input.id];
      if(v===undefined)continue;
      if(input.type==="checkbox")input.checked=v;
      else if(input.tagName!=="SELECT"||[...input.options].some(o=>o.value===v))input.value=v
    }
    enabled=new Set(draft.enabled);
    order=groups.map((group,i)=>group.slice().sort((a,b)=>draft.order[i].indexOf(a)-draft.order[i].indexOf(b)));
    update(draft.current);
    inspector(draft.inspector)
  }
  drafts.watch(draftKey);
  function markDraft(){
    if(!root.isConnected)return;
    const fields=Object.fromEntries(controls.map(el=>[el.id,el.type==="checkbox"?el.checked:el.value]));
    drafts.put(draftKey,{fields,order,enabled:[...enabled],current,inspector:!$("#inspector").hidden})
  }
  function keepSelection(){
    if(drafts.get(draftKey))markDraft()
  }
  root.addEventListener("click",e=>{
    if(e.target.closest("[data-step],#prevStep,#nextStep,#toggleInspector,#closeInspector"))keepSelection()
  });
  root.addEventListener("change",e=>{if(controls.includes(e.target))markDraft()});
  root.oninput=e=>{if(e.target.type!=="file"&&!dialog.contains(e.target)){changed();markDraft()}};
  $("#mode").onchange=()=>update();
  for(const id of ["fastp","runMethod","runQuant","runGsea","runPdf"])
    $("#"+id).onchange=()=>update(current);

  function reorder(from,to){
    if(!movable(from).includes(to)||from===to)return;
    const group=order.find(g=>g.includes(from)),target=group.indexOf(to);
    group.splice(group.indexOf(from),1);
    group.splice(target,0,from);
    update(from);inspector(true);markDraft()
  }
  canvas.ondragstart=e=>{
    const button=e.target.closest('[draggable="true"]');
    if(!button){e.preventDefault();return}
    dragged=button.dataset.step;
    e.dataTransfer.setData("text/plain",dragged);
    e.dataTransfer.effectAllowed="move";
    for(const node of canvas.children)node.classList.toggle("dropTarget",node!==button&&movable(dragged).includes(node.dataset.step))
  };
  function endDrag(){
    dragged=null;
    for(const node of canvas.children)node.classList.remove("dropTarget")
  }
  canvas.ondragend=endDrag;
  canvas.ondragover=e=>{
    if(dragged&&e.target.closest(".dropTarget"))e.preventDefault()
  };
  canvas.ondrop=e=>{
    const target=e.target.closest(".dropTarget");
    if(!target||!dragged)return;
    e.preventDefault();reorder(dragged,target.dataset.step);endDrag()
  };
  $("#stepActions").onclick=e=>{
    const button=e.target.closest("button");
    if(!button)return;
    if(button.dataset.shift){
      const ids=movable(current);
      reorder(current,ids[ids.indexOf(current)+Number(button.dataset.shift)]);
      const same=$(`#stepActions [data-shift="${button.dataset.shift}"]:not(:disabled)`);
      (same||$("#stepActions [data-shift]:not(:disabled)"))?.focus({preventScroll:true});
      return
    }
    const [label,next]=removal(current);
    if(next){
      popup("Modifier le parcours",`<p>${esc(label)} et terminer par « ${modes[next]} » ? Les résultats précédents seront conservés.</p>
        <button id="confirmRemove" class="primary">Confirmer</button>`);
      $("#confirmRemove").onclick=()=>{dialog.close();$("#mode").value=next;update();markDraft()}
    }else{
      enabled.delete(current);
      update();markDraft()
    }
  };

  function popup(title,body){
    dialog.innerHTML=`<div class="row spread"><h2 id="dialogTitle">${esc(title)}</h2>
      <button id="dialogClose" class="flat" aria-label="Fermer">${sym("close")}</button></div>
      ${body}<div id="dialogError" role="alert"></div>`;
    $("#dialogClose").onclick=()=>dialog.close();
    if(!dialog.open)dialog.showModal()
  }
  $("#addStep").onclick=()=>{
    const sampleCount=$("#samplePlan tbody")?.rows.length;
    const available=[];
    function offer(id,label,description,reason){
      if(!has(id))available.push(`<button data-add="${id}" ${reason?"disabled":""}>
        ${sym("plus")}<span><strong>${label}</strong><small>${esc(reason||description)}</small></span></button>`)
    }
    if(raw&&!$("#fastp").checked)offer("clean","Nettoyage","fastp et contrôle après filtrage");
    if(raw&&!salmon()&&mode()==="qc")offer("align","Alignement","STAR et Samtools");
    if(s.source!=="matrix")offer("counts","Quantification","Ajoute les prérequis nécessaires",!allowed.counts&&"Annotation GTF requise");
    offer("explore","Exploration","PCA et carte thermique",!allowed.explore&&"Annotation GTF requise");
    offer("de","Expression différentielle","Ajoute les étapes nécessaires aux contrastes",
      !s.contrasts.length?"Créez une version avec un contraste.":!allowed.de&&"Annotation GTF requise");
    offer("network","Coexpression","WGCNA sur les profils normalisés",
      !["explore","de"].includes(mode())?"Ajoutez l’exploration ou les contrastes.":sampleCount<15&&"15 échantillons minimum");
    offer("sets","Enrichissement","Surreprésentation et option GSEA",
      !has("de")?"Ajoutez l’expression différentielle.":!s.gmt&&"Ajoutez un fichier GMT dans une nouvelle version.");
    offer("splice","Usage des exons","limma diffSplice",
      !has("de")?"Ajoutez l’expression différentielle.":(s.source==="matrix"||salmon())&&!base.exon_table&&"Ajoutez une table d’exons dans une nouvelle version.");
    popup("Ajouter une étape",`<p>Les prérequis sont inclus automatiquement. Les étapes indépendantes se déplacent par glisser-déposer ou avec les flèches du panneau.</p>
      <div class="catalog">${available.join("")||"<p>Toutes les étapes disponibles sont présentes.</p>"}</div>`);
    $(".catalog").onclick=e=>{
      const button=e.target.closest("[data-add]");
      if(!button||button.disabled)return;
      const id=button.dataset.add;
      if(id==="clean")$("#fastp").checked=true;
      else if(id==="explore"&&has("de"))enabled.add("explore");
      else if(allowed[id])$("#mode").value=id;
      else enabled.add(id);
      dialog.close();update(id==="clean"?"qc":id);inspector(true);markDraft()
    }
  };

  function payload(){
    const config={mode:mode(),preprocess:raw&&$("#fastp").checked,
      pipeline:{source:s.source,steps:steps.map(x=>x.id),method:has("de")?value("runMethod"):"DESeq2",
        quantifier:salmon()?"Salmon":"featureCounts",pdf:$("#runPdf").checked,
        gsea:has("sets")&&$("#runGsea").checked,symbols:has("sets")&&$("#runSymbols").checked}};
    function number(step,id,title){
      const input=$("#"+id);
      if(!input.value||!input.checkValidity()||(id==="alpha"&&!(+input.value>0&&+input.value<1))){
        if(dialog.open)dialog.close();
        showStep(steps.find(x=>x.id===step));inspector(true);input.focus();
        throw Error(title)
      }
      return +input.value
    }
    if(has("align"))config.overhang=number("align","overhang","Vérifiez le nombre de bases pour STAR.");
    if(has("counts")&&!salmon())config.strand=+value("strand");
    if(config.preprocess)config.min_length=number("qc","minlen","Vérifiez la longueur minimale des lectures.");
    if(has("de"))config.alpha=number("de","alpha","Le seuil doit être compris strictement entre 0 et 1.");
    if(has("network"))config.pipeline.power=number("network","runPower","Choisissez une puissance entière entre 1 et 30.");
    return config
  }
  const url=`/api/studies/${item.id}/`;
  let diskOverride;
  async function submit(button,action){
    const stamp=revision,submittedDraft=drafts.get(draftKey);
    button.disabled=true;
    const label=button.innerHTML;
    button.textContent="Vérification…";
    $("#launchIssue").replaceChildren();
    try{
      const data=payload();
      const budget=await studio.task("budget/"+item.id+(action==="launch"?"?launch=true":""),data);
      if(!root.isConnected||stamp!==revision)return;
      if(action==="launch"&&budget.free<budget.estimate&&diskOverride!==stamp){
        diskOverride=stamp;
        throw Error(studio.space(budget)+" · Estimation indicative dépassée. Réduisez le plan ou cliquez à nouveau sur Lancer si vous avez vérifié l’espace nécessaire.")
      }
      diskOverride=undefined;
      if(action==="launch")button.textContent="Envoi…";
      const result=action==="launch"?await studio.task("submit/"+item.id,data):budget;
      if(action==="launch")monitor.track(result.id);
      if(action==="launch"&&submittedDraft&&submittedDraft===drafts.get(draftKey)){
        drafts.put(draftKey,null);drafts.background()
      }
      if(!root.isConnected)return;
      if(action==="launch"){
        if(stamp===revision)await openJob(result.id);
        else toast("Calcul lancé. Les modifications suivantes restent dans le brouillon.");
        return
      }
      if(stamp!==revision)return;
      $("#launchIssue").innerHTML=note(studio.space(budget)+" · "+(result.warnings.length?result.warnings.join(" "):
        "Plan compatible avec les métadonnées enregistrées. Les contrôles des fichiers et du modèle se poursuivront à l’exécution."),
        result.warnings.length?"warn":"planOk")
    }catch(e){
      if(root.isConnected&&stamp===revision)$("#launchIssue").innerHTML=note(e.message,"warn")
    }finally{button.disabled=false;button.innerHTML=label}
  }
  $("#verifyPlan").onclick=e=>submit(e.currentTarget,"check");
  $("#start").onclick=e=>submit(e.currentTarget,"launch");

  const connectModels=studio.models(url,payload,settings=>{restore(settings);inspector(true);markDraft()});
  $("#templates").onclick=async()=>{
    popup("Modèles de pipeline",`<p>Le modèle conserve les étapes et leurs réglages. Les données, les groupes et les contrastes restent ceux de l’expérience ouverte.</p>
      <form id="saveModel" class="row"><input aria-label="Nom du modèle" id="modelName" required maxlength="80" placeholder="Nom du modèle">
      <button class="primary">Enregistrer</button></form>
      <div id="modelDrop" class="planDrop">
        <span>JSON · Nextflow · Snakemake</span>
        <button type="button" id="importPlan">Importer</button>
        <small role="status"></small>
      </div>
      <div class="row"><select id="planFormat" aria-label="Format d’export">
        <option value="json">Oakley JSON</option><option value="nextflow">Nextflow · main.nf</option><option value="snakemake">Snakemake · Snakefile</option>
      </select><button id="exportPlan" class="flat">${download} Exporter</button></div>
      <small>Les exports natifs lancent le plan avec le moteur Oakley et OAKLEY_STUDY_ID.</small>
      <p class="studyID">OAKLEY_STUDY_ID=<code>${esc(item.id)}</code></p>
      <h3>Mes modèles</h3><div id="modelList" class="catalog">Chargement…</div>
      <button id="resetModel" class="flat">${sym("reload")} Revenir au pipeline initial</button>`);
    connectModels();
    const list=$("#modelList"),form=$("#saveModel");
    const error=message=>{
      if(dialog.open&&list.isConnected)$("#dialogError").innerHTML=note(message,"warn");
      else if(root.isConnected)$("#launchIssue").innerHTML=note(message,"warn")
    };
    $("#resetModel").onclick=()=>{dialog.close();restore(options);drafts.put(draftKey,null);state.textContent="Exécution locale · Nextflow";state.title=""};
    form.onsubmit=async e=>{
      e.preventDefault();
      const button=form.querySelector("button");
      button.disabled=true;
      try{
        const data=payload();
        await api(url+"templates?name="+encodeURIComponent(value("modelName")),data);
        if(list.isConnected&&dialog.open){dialog.close();state.textContent="Modèle enregistré";state.title="";toast("Modèle enregistré dans la bibliothèque locale.")}
      }catch(e){error(e.message)}
      finally{button.disabled=false}
    };
    try{
      const models=await api("/api/templates");
      if(!list.isConnected)return;
      list.innerHTML=models.map(({id,name,options:o})=>{
        const compatible=o.pipeline.source===s.source;
        const summary=[sources[o.pipeline.source],modes[o.mode],o.mode==="de"?o.pipeline.method:"",o.pipeline.steps.length+" étapes"].filter(Boolean);
        return `<button data-model="${id}" ${compatible?"":"disabled"}>${sym("layers")}
          <span><strong>${esc(name)}</strong><small>${esc(summary.join(" · "))}${compatible?"":" · Entrée incompatible"}</small></span>${sym("forward")}</button>`
      }).join("")||"<p>Aucun modèle enregistré.</p>";
      list.onclick=async e=>{
        const button=e.target.closest("[data-model]");
        if(!button||button.disabled)return;
        const model=models.find(x=>x.id===button.dataset.model);
        list.inert=true;
        try{
          const checked=await api(url+"check",model.options);
          if(!dialog.open||!list.isConnected)return;
          dialog.close();restore(model.options);inspector(true);markDraft();
          if(checked.warnings.length)$("#launchIssue").innerHTML=note(checked.warnings.join(" "),"warn");
          toast("Modèle appliqué · "+model.name)
        }catch(e){error(e.message)}
        finally{list.inert=false}
      }
    }catch(e){list.textContent=e.message}
  }
}
