"use strict";
const say=(fr,en)=>document.documentElement.lang==="en"?en:fr;
const machineTheme=matchMedia("(prefers-color-scheme: dark)");
function applyTheme(mode){
  const root=document.documentElement;
  root.dataset.mode=mode;
  root.dataset.theme=mode==="system"?(machineTheme.matches?"dark":"light"):mode
}
applyTheme(document.documentElement.dataset.mode);
machineTheme.addEventListener("change",()=>applyTheme(document.documentElement.dataset.mode));
const workflowPath=(id,label,folder=true)=>`<label for="${id}">${label}</label><div class="pick">
  <input id="${id}" placeholder="${say("Chemin absolu","Absolute path")}" autocomplete="off">
  ${bridge?`<button data-pick="${id}" data-folder="${folder?"yes":"no"}">${say("Parcourir","Browse")}</button>`:""}</div>`;
function feedback(button,output,action){
  button.onclick=async()=>{
    button.disabled=true;
    output.textContent=say("En cours…","Working…");
    try{output.textContent=(await action())||""}
    catch(e){output.textContent=e.message||String(e)}
    finally{button.disabled=false}
  }
}
async function checkVersion(manual){
  const v=await api("/api/releases");
  if(v.available)return say("Mise à jour disponible","Update available")+` · ${v.latest} · github.com/Imadioda/Oakley/releases`;
  if(manual)return say("Aucune version plus récente.","No newer version available.")
}
window.addEventListener("DOMContentLoaded",async()=>{
  try{
    if((await api("/api/preferences")).updates){
      const update=await checkVersion(false);
      if(update)toast(update)
    }
  }catch{/* Offline use must remain silent. */}
});
async function showSettings(){
  const prefs=await api("/api/preferences");
  switchTo("preferences",labels.preferences);
  page.innerHTML=`<div class="preferences">
    <section class="panel"><h2>${say("Interface","Interface")}</h2>
      <div class="setting"><label for="appearance">${say("Apparence","Appearance")}</label>
      <select id="appearance"><option value="light">${say("Clair","Light")}</option><option value="dark">${say("Sombre","Dark")}</option><option value="system">${say("Système","System")}</option></select></div>
      <div class="setting"><label for="language">${say("Langue","Language")}</label>
      <select id="language"><option value="fr">Français</option><option value="en">English</option></select></div>
    </section>
    <section class="panel"><h2>${say("Bibliothèque locale","Local library")}</h2>
      <p class="break">${esc(prefs.current)}</p>
      <details><summary>${say("Créer une sauvegarde","Create a backup")}</summary>
        ${workflowPath("backupPath",say("Dossier de destination","Destination folder"))}
        <label class="tick"><input id="includeInputs" type="checkbox">${say("Inclure les fichiers sources externes","Include external input files")}</label>
        <p>${say("L’archive contient les projets, historiques et résultats, hors caches de travail. Elle peut contenir des données sensibles. Sans les sources, conservez vos originaux pour relancer les analyses.","The archive contains projects, history and results, excluding caches. It may contain sensitive data. Keep the originals to rerun analyses if you omit inputs.")}</p>
        <p>${say("Les journaux, paramètres et chemins sont inclus. Le ZIP n’est pas chiffré. Conservez-le dans un emplacement privé.","Logs, parameters and paths are included. Keep this unencrypted ZIP in a private location.")}</p>
        <div id="backupReview" role="status"></div>
        <button id="backup">${say("Vérifier le contenu","Review contents")}</button></details>
      <details><summary>${say("Restaurer une copie","Restore a copy")}</summary>
        ${workflowPath("restorePath",say("Archive ZIP Oakley","Oakley ZIP archive"),false)}
        <label class="tick"><input id="trusted" type="checkbox">${say("Cette sauvegarde provient d’une source de confiance.","I trust the source of this backup.")}</label>
        <p>${say("Oakley vérifiera les empreintes et créera une bibliothèque séparée. L’original restera accessible.","Oakley will verify checksums and create a separate library. The original will stay available.")}</p>
        <button id="restoreLibrary">${say("Restaurer","Restore")}</button></details>
      <div id="librarySelect" hidden><label for="nextLibrary">${say("Au prochain démarrage","On next launch")}</label>
      <div class="pick"><select id="nextLibrary"></select><button id="useLibrary">${say("Appliquer","Apply")}</button></div></div>
      <p id="transferInfo" role="status" class="break"></p>
    </section>
    <section class="panel">
      <div class="row spread"><h2>${say("Diagnostic local","Local diagnostics")}</h2>
      <button id="diagnose">${say("Vérifier l’installation","Check installation")}</button></div>
      <p>${say("Contrôle des versions de Python, Java et R, des bibliothèques R, de l’intégrité de Nextflow et de la présence des autres outils. Aucune installation automatique.","Check Python, Java and R versions, R packages, Nextflow integrity and the presence of other tools. Nothing is installed automatically.")}</p>
      <p id="diagnosticStatus" role="status"></p><div id="diagnosticResults"></div>
      <details><summary>${say("Données et accès réseau","Data and network access")}</summary>
      <p>${say("La bibliothèque et les résultats sont locaux. Les imports distants, les catalogues et la vérification des versions contactent des services externes. STRING reçoit les identifiants sélectionnés après confirmation.","Your library and results are local. Remote imports, catalogues and update checks contact external services. STRING receives selected identifiers after confirmation.")}</p>
      <p>${say("Les scripts importés s’exécutent avec vos droits et peuvent accéder aux fichiers et au réseau. Inspectez leur contenu avant de les lancer.","Imported scripts run with your permissions and can access files and the network. Inspect their contents before running them.")}</p></details>
    </section>
    <section class="panel"><div class="row spread"><h2>Oakley ${prefs.version}</h2>
    <button id="checkRelease">${say("Vérifier les mises à jour","Check for updates")}</button></div>
    <label class="tick"><input id="checkUpdates" type="checkbox">${say("Vérifier les versions sur GitHub au démarrage","Check GitHub for new versions on startup")}</label>
    <p id="updateInfo" role="status"></p></section></div>`;
  const theme=$("#appearance"),lang=$("#language"),updates=$("#checkUpdates");
  theme.value=prefs.theme;lang.value=prefs.language;updates.checked=prefs.updates;
  theme.onchange=lang.onchange=updates.onchange=async()=>{
    theme.disabled=lang.disabled=updates.disabled=true;
    try{
      const changed=lang.value!==prefs.language;
      if(changed){
        if(!await nativeFiles.confirmDiscard()){lang.value=prefs.language;return}
        await window.flushOakley()
      }
      Object.assign(prefs,await api("/api/preferences",{theme:theme.value,language:lang.value,updates:updates.checked}));
      applyTheme(prefs.theme);
      if(changed){
        nativeFiles.allowReload();
        history.replaceState(null,"","/#"+token);
        location.reload()
      }
    }catch(e){theme.value=prefs.theme;lang.value=prefs.language;updates.checked=prefs.updates;toast(e.message)}
    finally{theme.disabled=lang.disabled=updates.disabled=false}
  };
  function libraries(data){
    $("#librarySelect").hidden=data.libraries.length<2;
    $("#nextLibrary").innerHTML=data.libraries.map(l=>`<option value="${l.key}" ${data.next===l.path?"selected":""}>${esc(l.path)}</option>`).join("")
  }
  libraries(prefs);
  const diagnosis=$("#diagnosticResults");
  feedback($("#diagnose"),$("#diagnosticStatus"),async()=>{
    diagnosis.replaceChildren();
    const data=await studio.task("diagnose",{});
    const missing=data.checks.filter(row=>!row.ok);
    const advice={
      setup:"bash scripts/setup.sh",qc:"bash scripts/setup_qc.sh",snakemake:"bash scripts/setup_snakemake.sh",
      R:say("Vérifiez R et les paquets indiqués dans la bibliothèque R locale.","Check R and the listed packages in your local R library."),
      tools:say("Vérifiez le PATH et les outils manquants.","Check PATH and the missing tools."),
      pdf:say("Chrome ou Chromium est facultatif pour le PDF. Le HTML reste disponible.","Chrome or Chromium is needed for PDF only. HTML remains available.")
    };
    const fixes=[...new Set(missing.map(x=>advice[x.group]))];
    diagnosis.innerHTML=`<details ${missing.length?"open":""}><summary>${say("Détail des contrôles","Check details")}</summary>
      <ul>${data.checks.map(x=>`<li>${x.ok?"✓":"<strong>"+say("À vérifier","Check")+"</strong>"} ${esc(x.label)} <small>${esc(x.detail)}</small></li>`).join("")}</ul>
      <p class="break">${say("Dossier d’installation","Installation folder")} · ${esc(data.root)}</p>
      ${fixes.map(x=>`<p>${esc(x)}</p>`).join("")}
      ${data.managed&&missing.some(x=>x.group!=="pdf")?`<p>${say("Après sauvegarde, fermez Oakley. Depuis ce dossier, prévisualisez les changements du gestionnaire de paquets puis retirez --dry-run pour réparer.","Back up and close Oakley first. From this folder, preview package manager changes then remove --dry-run to repair.")}</p><code>bash scripts/install.sh --repair --dry-run</code>`:""}</details>`;
    return num(data.checks.length-missing.length)+" / "+num(data.checks.length)+say(" contrôles réussis · "," checks passed · ")+(data.free/2**30).toFixed(1)+say(" Gio libres"," GiB free")
  });
  const output=$("#transferInfo");
  const review=$("#backupReview"),backup=$("#backup"),input=$("#includeInputs"),destination=$("#backupPath");
  let reviewed="";
  function resetBackup(){
    reviewed="";review.replaceChildren();backup.textContent=say("Vérifier le contenu","Review contents")
  }
  input.onchange=destination.oninput=resetBackup;
  feedback(backup,output,async()=>{
    const path=$("#backupPath").value.trim();
    if(!path)throw Error(say("Choisissez une destination.","Choose a destination."));
    const request={path,include_inputs:input.checked},key=JSON.stringify(request);
    if(reviewed!==key){
      const data=await studio.task("backup-preview",request);
      if(!review.isConnected||input.checked!==request.include_inputs||destination.value.trim()!==path)return;
      const names={links:say("Liens symboliques","Symbolic links"),hidden:say("Éléments masqués","Hidden items"),cache:say("Caches de travail","Work caches"),internal:say("Éléments internes remplacés ou exclus","Internal items replaced or excluded")};
      review.innerHTML=`<p><b>${num(data.count)} ${say("fichiers","files")}</b> · ≈ ${num(Math.ceil(data.size/1048576))} MiB</p>
        <small>${Object.entries(data.excluded).map(([k,n])=>names[k]+" · "+n).join(" / ")}</small>
        ${data.examples.length?`<details><summary>${say("Exemples d’exclusions","Sample exclusions")}</summary><ul class="break">${data.examples.map(f=>`<li>${esc(f)}</li>`).join("")}</ul></details>`:""}`;
      if(data.free<data.size+1048576)throw Error(say("Espace disque insuffisant.","Insufficient disk space."));
      reviewed=key;backup.innerHTML=download+say("Créer le ZIP","Create ZIP");return
    }
    const data=await studio.task("backup",request);
    resetBackup();
    return say("Sauvegarde créée","Backup saved")+" · "+data.path+" · "+num(data.count)+say(" fichiers inclus"," files included")
  });
  feedback($("#restoreLibrary"),output,async()=>{
    const path=$("#restorePath").value.trim();
    if(!path||!$("#trusted").checked)throw Error(say("Sélectionnez un ZIP de confiance.","Select a trusted ZIP file."));
    const data=await studio.task("restore-library",{path,trusted:true});
    const choices=await api("/api/preferences");
    if(output.isConnected){libraries(choices);$("#nextLibrary").value=data.id}
    return say("Copie vérifiée. Cliquez sur Appliquer pour l’ouvrir au prochain démarrage.","Copy verified. Click Apply to open it on next launch.")
  });
  feedback($("#useLibrary"),output,async()=>{
    await api("/api/library/select?key="+encodeURIComponent($("#nextLibrary").value),{});
    return say("Quittez et relancez Oakley pour changer de bibliothèque.","Quit and reopen Oakley to switch libraries.")
  });
  feedback($("#checkRelease"),$("#updateInfo"),()=>checkVersion(true))
}

const nativeFiles=(()=>{
  let draft={engine:"auto",text:"",params:"{}",directory:""},watch="";
  let original={...draft},skipUnload=false;
  const dirty=()=>draft.text!==original.text||draft.params!==original.params||draft.directory!==original.directory;
  const fileName=e=>e==="nextflow"?"main.nf":"Snakefile";
  async function decode(file){
    if(typeof file.text==="string")return file.text;
    const bytes=await file.arrayBuffer();
    try{return new TextDecoder("utf-8",{fatal:true}).decode(bytes)}
    catch{throw Error(say("Encodage invalide. Réenregistrez le fichier en UTF-8 avant de l’importer.","Invalid encoding. Save the file as UTF-8 before importing it."))}
  }
  async function exportDraft(){
    const snapshot=draft,engine=snapshot.engine==="auto"?detect("",snapshot.text):snapshot.engine;
    if(!engine)throw Error(say("Sélectionnez le moteur dans Workflows.","Choose an engine in Workflows."));
    if(await studio.downloadText(fileName(engine),snapshot.text)){
      original={...original,text:snapshot.text};
      if($("#draftHint"))$("#draftHint").textContent=dirty()?say("Paramètres modifiés","Parameters changed"):""
    }
  }
  async function confirmDiscard(){
    if(!dirty())return true;
    const dialog=$("#replaceDraft");
    if(dialog.open)return false;
    dialog.innerHTML=`<h2 id="replaceTitle">${say("Abandonner les modifications du script ?","Discard script changes?")}</h2>
      <p>${say("Le texte, les paramètres JSON et le dossier de travail seront remplacés. L’export enregistre seulement le texte et vous laisse revenir au brouillon.","The text, JSON parameters and working directory will be replaced. Export saves only the script and returns you to the draft.")}</p>
      <div class="row"><button id="keepScript" autofocus>${say("Annuler","Cancel")}</button>
      <button id="copyScript" ${draft.text.trim()?"":"disabled"}>${download} ${say("Exporter le texte","Export text")}</button>
      <button class="danger" id="discardScript">${say("Abandonner","Discard")}</button></div>`;
    const decision=new Promise(resolve=>{
      dialog.onclose=()=>resolve(dialog.returnValue)
    });
    $("#keepScript").onclick=()=>dialog.close("keep");
    $("#copyScript").onclick=()=>dialog.close("export");
    $("#discardScript").onclick=()=>dialog.close("discard");
    dialog.returnValue="keep";dialog.showModal();
    const result=await decision;
    if(result==="export"){
      try{await exportDraft()}catch(e){toast(e.message)}
    }
    return result==="discard"
  }
  window.confirmOakleyExit=confirmDiscard;
  if(!bridge)window.addEventListener("beforeunload",event=>{
    if(!skipUnload&&dirty()){event.preventDefault();event.returnValue=""}
  });
  function detect(name,text){
    if(/\.nf$/i.test(name))return "nextflow";
    if(/(?:^Snakefile$|\.smk$)/i.test(name))return "snakemake";
    const nf=/^\s*(?:nextflow\.enable|process\s+\w+\s*\{|workflow\s*[{])/m.test(text);
    const sm=/^\s*(?:rule\s+\w+\s*:|checkpoint\s+\w+\s*:)/m.test(text);
    return nf===sm?"":nf?"nextflow":"snakemake"
  }
  async function read(file,engine="auto"){
    if(file.error)throw Error(file.error);
    if(file.size>1048576)throw Error("1 MiB maximum");
    const text=await decode(file);
    if(!text.trim()||text.includes("\0"))throw Error(say("Fichier texte vide ou invalide.","Empty or invalid text file."));
    engine=engine==="auto"?detect(file.name,text):engine;
    if(!engine)throw Error(say("Moteur non reconnu. Sélectionnez-le dans Workflows.","Unknown engine. Choose one in Workflows."));
    return {text,engine}
  }
  const engineName=x=>x==="nextflow"?"Nextflow":"Snakemake";
  async function open(script){
    const req=epoch,summary=await api("/api/native");
    if(req!==epoch||script&&!await confirmDiscard())return;
    if(req!==epoch)return;
    switchTo("workflows","Workflows");
    if(script){draft={...script,params:"{}",directory:""};original={...draft}}
    page.innerHTML=`<div class="nativeGrid"><section class="panel">
      <div class="row spread"><h2>${say("Script local","Local script")}</h2><select id="engine" aria-label="${say("Moteur","Engine")}">
        <option value="auto">${say("Détection automatique","Auto-detect")}</option><option value="nextflow">Nextflow</option><option value="snakemake">Snakemake</option></select></div>
      <div class="planDrop" id="nativeDrop"><span>${sym("layers")} ${say("Déposez un fichier","Drop a file")} · .nf, .smk, Snakefile</span>
      <button id="loadNative">${say("Importer","Import")}</button><input id="nativeFile" type="file" hidden></div>
      <textarea id="code" aria-label="Script" spellcheck="false" autocapitalize="off" placeholder="${say("Ou collez le script ici…","Or paste your script here…")}"></textarea>
      <div class="row spread"><small id="detected"></small><small id="draftHint" role="status"></small><button class="flat" id="exportNative">${download} ${say("Exporter","Export")}</button></div>
      <details><summary>${say("Paramètres et dossier de travail","Parameters and working directory")}</summary>
        <label for="nativeParams">${say("Paramètres JSON","JSON parameters")}</label><textarea id="nativeParams" spellcheck="false"></textarea>
        ${workflowPath("workDirectory",say("Dossier de travail facultatif","Optional working directory"))}
        <p>${say("Par défaut, chaque exécution dispose d’un dossier distinct. Importez un script autonome. Les modules externes et les fichiers de configuration ne sont pas copiés.","By default each run has a separate folder. Import a self-contained script. External modules and configuration files are not copied.")}</p>
      </details>
      <label class="tick"><input type="checkbox" id="trustScript">${say("J’ai vérifié ce script et son environnement. Il peut lire, modifier et transmettre mes fichiers.","I trust this script and its environment. It can read, modify and transmit my files.")}</label>
      <div class="row"><button id="runNative" class="primary">${sym("run")}${say("Exécuter","Run")}</button><span id="nativeMessage" role="status" class="break"></span></div>
    </section><div><section class="panel"><h2>${say("Exécutions","Runs")}</h2><div id="runList"></div></section>
    <section class="panel" id="nativeLog" hidden></section>
    <div class="panel"><h2>${say("Pipeline visuel","Visual pipeline")}</h2><p>${say("Pour exporter un plan Oakley, ouvrez une expérience puis Pipeline → Modèles. Vous pouvez y réimporter les fichiers générés. Les scripts libres restent éditables ici.","To export an Oakley plan, open an experiment and choose Pipeline → Templates. Reimport the generated files there. Edit native scripts here.")}</p></div></div></div>`;
    const source=$("#code"),engine=$("#engine"),params=$("#nativeParams"),dir=$("#workDirectory"),trust=$("#trustScript"),run=$("#runNative"),msg=$("#nativeMessage"),log=$("#nativeLog"),list=$("#runList");
    const selectedEngine=()=>engine.value==="auto"?detect("",source.value):engine.value;
    let sending=false,manual=false;
    function refresh(){
      const e=selectedEngine();
      $("#detected").textContent=e?engineName(e)+(summary.engines[e]?" · "+say("Disponible","Available"):" · "+say("Non installé","Not installed")):say("Sélectionnez un moteur ou importez un script","Select an engine or import a script");
      run.disabled=sending||!trust.checked||!source.value.trim()||!summary.engines[e];
      $("#exportNative").disabled=!e||!source.value.trim()
    }
    function changed(){
      draft={text:source.value,engine:engine.value,params:params.value,directory:dir.value};
      $("#draftHint").textContent=dirty()?say("Modifications en mémoire","Unsaved changes"):"";
      trust.checked=false;msg.textContent="";refresh()
    }
    function fill(script,replace=false){
      if(replace)original={text:script.text,params:script.params??"{}",directory:script.directory||""};
      source.value=script.text;engine.value=script.engine;
      params.value=script.params??"{}";dir.value=script.directory||"";changed()
    }
    fill(draft);
    for(const input of [source,engine,params,dir])input.oninput=input.onchange=changed;
    engine.onchange=()=>{manual=engine.value!=="auto";changed()};
    trust.onchange=refresh;
    async function load(file){
      try{
        if(!file)return;
        const script=await read(file,manual?engine.value:"auto");
        if(source.isConnected&&await confirmDiscard()&&source.isConnected)fill(script,true)
      }catch(e){msg.textContent=e.message}
    }
    $("#nativeDrop").importPipeline=load;
    $("#loadNative").onclick=async()=>{
      if(bridge)await load(await bridge.postMessage({action:"pickPipeline"}));
      else $("#nativeFile").click()
    };
    $("#nativeFile").onchange=e=>{load(e.target.files[0]);e.target.value=""};
    $("#exportNative").onclick=()=>exportDraft().catch(e=>msg.textContent=e.message);
    const ref=id=>id.slice(0,8);
    const runDate=t=>new Date(t*1000).toLocaleString(document.documentElement.lang,{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",second:"2-digit"});
    async function show(id,restore=false){
      watch=id;
      try{
        const r=await api("/api/native/"+id);
        if(!source.isConnected||id!==watch)return;
        if(restore){
          if(!await confirmDiscard()||!source.isConnected||id!==watch)return;
          fill({...r,params:JSON.stringify(r.params,null,2),directory:r.directory.endsWith("/"+id+"/outputs")?"":r.directory},true)
        }
        list.querySelectorAll("button").forEach(button=>button.setAttribute("aria-current",String(button.dataset.run===id)));
        log.hidden=false;
        log.innerHTML=`<div class="row spread"><h2>${engineName(r.engine)} <code>${esc(ref(id))}</code></h2>${badge(r.status)}</div>
          <p class="break selectable">${esc(r.directory)}</p>
          ${r.log?`<pre tabindex="0">${esc(r.log)}</pre>`:""}
          <div class="row">${bridge?`<button id="openOutputs">${sym("folder")} ${say("Afficher dans Finder","Show in Finder")}</button>`:""}<button id="reloadSource">${say("Recharger le script","Reload script")}</button>
          ${active(r.status)?`<button class="danger" id="stopScript">${say("Arrêter","Stop")}</button>`:""}</div>`;
        if(bridge)$("#openOutputs").onclick=()=>bridge.postMessage({action:"reveal",path:r.directory}).catch(e=>msg.textContent=e.message);
        $("#reloadSource").onclick=()=>show(id,true);
        const row=list.querySelector(`[data-run="${id}"]`);
        if(row)row.querySelector(".badge").outerHTML=badge(r.status);
        if(active(r.status)){
          $("#stopScript").onclick=()=>api("/api/native/"+id+"/cancel",{}).catch(e=>msg.textContent=e.message);
          clearTimeout(timer);timer=setTimeout(()=>show(id),1800)
        }
      }catch(e){msg.textContent=e.message}
    }
    function historyList(rows){
      list.innerHTML=rows.map(r=>`<button data-run="${esc(r.id)}"><span>${engineName(r.engine)} <code>${esc(ref(r.id))}</code><small>${runDate(r.created)}</small></span>${badge(r.status)}</button>`).join("")||`<p>${say("Les journaux et les dossiers de sortie apparaîtront ici.","Logs and output folders will appear here.")}</p>`;
      list.querySelectorAll("button").forEach(row=>row.onclick=()=>show(row.dataset.run))
    }
    historyList(summary.runs);
    if(summary.runs.length)show(summary.runs[0].id);
    run.onclick=async()=>{
      if(run.disabled)return;
      sending=true;refresh();
      try{
        let obj;
        try{obj=JSON.parse(params.value||"{}")}catch{throw Error(say("Paramètres JSON invalides.","Invalid JSON parameters."))}
        const {id}=await api("/api/native/launch",{text:source.value,engine:selectedEngine(),directory:dir.value.trim(),confirmed:trust.checked,params:obj});
        trust.checked=false;
        const rows=await api("/api/native");
        if(source.isConnected){historyList(rows.runs);show(id)}
      }catch(e){msg.textContent=e.message}
      finally{sending=false;if(source.isConnected)refresh()}
    }
  }
  return {open,read,detect,decode,confirmDiscard,allowReload(){skipUnload=true}}
})();
