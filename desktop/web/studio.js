"use strict";

const studio=(()=>{
  const dialog=$("#studio");
  const size=n=>n>=2**30?(n/2**30).toFixed(2)+" Gio":n>=2**20?(n/2**20).toFixed(1)+" Mio":num(n)+" octets";
  const space=b=>"Estimation disque ≈ "+size(b.estimate)+" · Disponible "+size(b.free);
  function open(title,html){
    dialog.innerHTML=`<div class="row spread"><h2 id="studioTitle">${esc(title)}</h2>
      <button id="studioClose" class="flat" aria-label="Fermer">${sym("close")}</button></div>
      ${html}<div id="studioError" role="alert"></div>`;
    $("#studioClose").onclick=()=>dialog.close();
    if(!dialog.open)dialog.showModal()
  }
  function safely(fn){
    return async e=>{
      const button=e.currentTarget;
      button.disabled=true;
      try{await fn(e)}
      catch(err){
        if(dialog.open)$("#studioError").innerHTML=note(err.message||err,"warn");
        else toast(err.message||err)
      }finally{button.disabled=false}
    }
  }
  async function downloadText(name,text){
    if(new Blob([text]).size>8000000)throw Error("Export supérieur à 8 Mo. Réduisez la sélection.");
    if(bridge){
      const path=await bridge.postMessage({action:"export",name,text});
      if(path)toast("Fichier enregistré dans "+path);
      return Boolean(path)
    }else{
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([text],{type:name==="Snakefile"?"application/octet-stream":"text/plain;charset=utf-8"}));
      a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000);return true
    }
  }
  function setField(field,path){
    field.value=path;
    field.dispatchEvent(new Event("input",{bubbles:true}))
  }
  async function sheet(src){
    const target=$("#samples_csv"),origin=target.value.trim();
    const columns=["sample_id","group","replicate","batch"];
    if(src==="fastq")columns.push("fastq_r1","fastq_r2");
    const rows=origin?(await api("/api/studio/preview",{path:origin,sheet:true})).rows:[columns,columns.map(()=>"")];
    if(!target.isConnected)return;
    const headers=rows.shift();
    open("Feuille d’échantillons",`<p>Les modifications créent une copie locale du CSV. Les chemins des lectures deviennent absolus.</p>
      <div id="sheetGrid" class="scroll"><table><thead><tr>${headers.map(x=>`<th>${esc(x)}</th>`).join("")}<th></th></tr></thead><tbody></tbody></table></div>
      <div class="row spread"><button id="appendRow">${sym("plus")} Ligne</button>
      <button id="writeSheet" class="primary">Utiliser une copie</button></div>`);
    const body=$("#sheetGrid tbody");
    function add(row){
      if(body.children.length>=500)return;
      const line=body.insertRow();
      headers.forEach((h,i)=>{
        const field=document.createElement("input");
        field.value=row[i]||"";field.setAttribute("aria-label",h);
        line.insertCell().append(field)
      });
      const remove=document.createElement("button");
      remove.innerHTML=sym("close");remove.setAttribute("aria-label","Retirer la ligne");
      remove.onclick=()=>line.remove();line.insertCell().append(remove)
    }
    rows.forEach(add);
    $("#appendRow").onclick=()=>{add([]);body.lastElementChild.querySelector("input").focus()};
    $("#writeSheet").onclick=safely(async()=>{
      const data=[...body.rows].map(r=>[...r.querySelectorAll("input")].map(x=>x.value));
      const result=await api("/api/studio/sheet",{origin,source:src,rows:[headers,...data]});
      if(!body.isConnected||!dialog.open)return;
      setField(target,result.path);dialog.close();toast("Copie validée · "+data.length+" échantillons")
    })
  }
  function inputs(src){
    if(!bridge)$("#inputs").insertAdjacentHTML("afterbegin",`<p class="pathHelp">${say("Collez le chemin absolu du fichier ou du dossier. Dans le Finder, utilisez ⌥⌘C. Sous WSL, indiquez le chemin Linux.","Paste the absolute file or folder path. Use ⌥⌘C in Finder. In WSL use the Linux path.")}</p>`);
    if(src==="bam")return;
    $("#inputs").insertAdjacentHTML("afterbegin",`<div class="dropHint row spread"><span>${bridge?"Déposez vos fichiers depuis le Finder":"Chemins des fichiers locaux"}<small>${src==="matrix"?"CSV · TSV":"CSV · FASTA · GTF · GFF3"}</small></span><button id="sheet">${sym("matrix")} Éditer le CSV</button></div>`);
    $("#sheet").onclick=safely(()=>sheet(src));
    for(const field of document.querySelectorAll('#inputs [data-path="file"]')){
      const button=field.parentElement.querySelector("[data-pick]")||field;
      const show=document.createElement("button");
      show.textContent="Aperçu";
      show.onclick=safely(async()=>{
        const path=field.value.trim(),r=await api("/api/studio/preview",{path});
        if(field.isConnected)open(path.split("/").pop(),`<small>${size(r.size)} · ${r.clipped?"Extrait":"Fichier complet"}</small><pre>${esc(r.text)}</pre>`)
      });
      button.after(show)
    }
  }
  function pipelineTarget(){
    if($("#nativeDrop"))return $("#nativeDrop");
    const pane=$("#pane-pipeline");
    if(!pane||pane.hidden)return null;
    const modal=$("dialog[open]");
    if(modal)return modal.querySelector("#modelDrop");
    return pane.querySelector("#pipelineDrop")
  }

  window.oakleyDrag=active=>{
    document.querySelectorAll(".receivingFiles").forEach(el=>el.classList.remove("receivingFiles"));
    if(!active)return;
    const target=pipelineTarget()||(!$("dialog[open]")&&($("#entry")?.hidden?$("#gmt")?.closest(".pick"):$(".dropHint")));
    if(target)target.classList.add("receivingFiles")
  };

  function fileTarget(x,y){
    if(!Number.isFinite(x)||!Number.isFinite(y))return "";
    return document.elementFromPoint(x,y)?.closest(".pick")?.querySelector("[data-pick]")?.dataset.pick||""
  }
  window.oakleyDrop=async (paths,documentData,x,y)=>{
    window.oakleyDrag(false);
    const target=pipelineTarget();
    if(target){
      const file=paths.length===1&&documentData?documentData:{error:"Déposez un seul fichier JSON, .nf, .smk ou Snakefile."};
      return target.importPipeline(file)
    }
    const entry=$("#entry"),stamp=epoch,source=$("#inputs")?.firstElementChild;
    try{
      if($("dialog[open]"))throw Error("Fermez la fenêtre avant de déposer les données.");
      if(!entry||entry.inert)throw Error("Déposez les données dans une expérience ou le JSON dans l’onglet Pipeline.");
      if(documentData)throw Error("Importez le JSON dans Pipeline après avoir vérifié les données et créé l’expérience.");
      if(!paths.length||paths.length>5)throw Error("Déposez un fichier par champ.");
      const step=entry.hidden,field=paths.length===1?fileTarget(x,y):"";
      const fields=new Map();
      for(const path of paths){
        let key;
        if(!step&&$("#bam_dir")&&paths.length===1)key="bam_dir";
        else{
          const {kind}=await api("/api/studio/preview",{path});
          key=kind;
          if(field==="transcriptome"&&kind==="fasta")key=field;
          if(field==="gene_map"&&(kind==="annotation"||/\.tsv$/i.test(path)))key=field;
          if(field==="exon_table"&&/\.tsv$/i.test(path))key=field;
          if(kind==="fastq_r1")throw Error("Indiquez les chemins FASTQ dans la colonne fastq_r1 du CSV, puis déposez ce CSV.");
          if(key==="gmt"&&!step)throw Error("Déposez le GMT après vérification, dans Enrichissement et GSEA.");
        }
        if(stamp!==epoch||entry.hidden!==step||entry.inert||source!==$("#inputs")?.firstElementChild||$("dialog[open]"))return;
        const input=key&&document.getElementById(key);
        if(!input||!(step?$("#checked"):entry).contains(input))
          throw Error("Fichier incompatible avec cette étape · "+path.split("/").pop());
        if(fields.has(key))throw Error("Plusieurs fichiers pour le même champ. Déposez-les séparément.");
        fields.set(key,path)
      }
      if([...fields].some(([key,path])=>value(key)&&value(key)!==path))
        throw Error("Videz le champ concerné avant de remplacer son fichier.");
      for(const [key,path] of fields){
        const input=$("#"+key);
        const details=input.closest("details");
        if(details)details.open=true;
        setField(input,path);
        if(key==="gmt"&&!value("collection"))setField($("#collection"),path.split("/").pop().replace(/\.gmt$/i,""))
      }
      toast(fields.size===1?"Fichier ajouté · "+paths[0].split("/").pop():fields.size+" fichiers ajoutés")
    }catch(err){toast(err.message||err)}
  };

  // In a browser the File API exposes JSON content, but not Finder paths.
  // Never intercept the text/plain drags used to reorder pipeline steps.
  const fileDrag=e=>Array.from(e.dataTransfer?.types||[]).includes("Files");
  document.addEventListener("dragover",e=>{
    if(!fileDrag(e))return;
    e.preventDefault();e.dataTransfer.dropEffect="copy";window.oakleyDrag(true)
  });
  document.addEventListener("dragleave",e=>{if(!e.relatedTarget)window.oakleyDrag(false)});
  document.addEventListener("drop",e=>{
    if(!fileDrag(e))return;
    e.preventDefault();window.oakleyDrag(false);
    const target=pipelineTarget(),files=e.dataTransfer.files;
    if(target)target.importPipeline(files.length===1?files[0]:{error:"Déposez un seul pipeline."});
    else toast("Le navigateur masque les chemins locaux. Utilisez l’application Mac ou saisissez les chemins dans les champs.")
  });

  function balance(samples){
    const batches=[...new Set(samples.map(s=>s.batch))];
    if(batches.length<2)return "";
    const groups=[...new Set(samples.map(s=>s.group))];
    return `<details class="section"><summary>Répartition par groupe et par lot</summary>${table(["Groupe",...batches.map(x=>x||"Sans lot")],groups.map(g=>tr([esc(g),...batches.map(b=>samples.filter(s=>s.group===g&&s.batch===b).length)])).join(""))}</details>`
  }
  function models(url,payload,apply){
    const pane=$("#pane-pipeline"),modal=$("#pipelineDialog");
    let importing=false;
    function connect(zone){
      const button=zone.querySelector("button");
      const message=zone.querySelector("[role=status]");
      function error(err){
        message.className="importError";
        message.textContent=err.message||String(err);
        message.scrollIntoView({block:"nearest"})
      }
      async function load(source){
        if(importing||zone!==pipelineTarget())return;
        importing=true;button.disabled=true;
        message.className="";message.textContent="Lecture du modèle…";
        try{
          const file=await source;
          if(!file){message.textContent="";return}
          if(file.error)throw Error(file.error);
          let data;
          if(!/\.json$/i.test(file.name)){
            const script=await nativeFiles.read(file);
            const checked=await api("/api/native/inspect",script);
            if(zone!==pipelineTarget())return;
            if(!checked.options){
              if(modal.open)modal.close();
              await nativeFiles.open(script);return
            }
            data={schema:"oakley.pipeline/1",options:checked.options}
          }else{
            if(file.size>65536)throw Error("Modèle supérieur à 64 Kio.");
            const text=await nativeFiles.decode(file);
            try{data=JSON.parse(text.replace(/^\uFEFF/,""))}
            catch{throw Error("JSON illisible. Vérifiez le contenu du fichier.")}
          }
          if(data?.schema!=="oakley.pipeline/1"||!data.options?.pipeline)
            throw Error("Modèle de pipeline Oakley attendu. Les copies d’expérience s’ouvrent dans Stockage local.");
          if(zone!==pipelineTarget())return;
          message.textContent="Vérification de la compatibilité…";
          const result=await api(url+"model",data.options);
          if(zone!==pipelineTarget())return;
          if(modal.open)modal.close();
          apply(result.options);
          const status=pane.querySelector("#pipelineDrop [role=status]");
          status.className="importSuccess";
          status.textContent="Modèle appliqué · "+file.name;
          toast("Modèle validé et appliqué · "+file.name)
        }catch(err){if(zone===pipelineTarget())error(err)}
        finally{importing=false;button.disabled=false}
      }
      zone.importPipeline=load;
      button.onclick=()=>{
        if(importing)return;
        if(bridge){
          load(bridge.postMessage({action:"pickPipeline"}));
          return
        }
        const file=document.createElement("input");
        file.type="file";file.hidden=true;
        zone.querySelector('input[type="file"]')?.remove();
        zone.append(file);
        file.onchange=()=>{const chosen=file.files[0];file.remove();if(chosen)load(chosen)};
        file.click()
      }
    }
    connect($("#pipelineDrop"));
    return ()=>{
      connect($("#modelDrop"));
      const button=$("#exportPlan");
      button.onclick=async()=>{
        try{
          const checked=await api(url+"model",payload());
          const engine=$("#planFormat").value;
          if(engine==="json")return await downloadText("oakley-pipeline.json",JSON.stringify(checked,null,2));
          const file=await api("/api/native/export/"+engine,checked.options);
          await downloadText(file.name,file.text)
        }catch(e){if(button.isConnected&&modal.open)$("#dialogError").innerHTML=note(e.message||e,"warn")}
      }
    }
  }

  async function storage(){
    open("Stockage local",'<div id="storageLoading" role="status">Inventaire des caches Nextflow…</div>');
    const loading=$("#storageLoading");
    const [data,tools]=await Promise.all([task("storage",{}),api("/api/studio/tools")]);
    if(!loading.isConnected||!dialog.open)return;
    open("Stockage local",`<strong>${size(data.free)} disponibles</strong><small class="break">${esc(data.root)}</small>
      <div class="section"><button id="restoreStudy">Ouvrir une copie d’expérience</button><input id="studyFile" hidden type="file" accept=".json">
      <small>Utilisez un JSON Oakley de confiance. Vérifiez les chemins avant de créer l’expérience.</small></div>
      <details class="section"><summary>Outils détectés · ${Object.values(tools).filter(Boolean).length} / ${Object.keys(tools).length}</summary>
      <p>Vérification des exécutables locaux. Les versions et les bibliothèques R sont à vérifier séparément.</p>
      ${table(["Outil","Emplacement"],Object.entries(tools).map(([k,v])=>tr([esc(k),esc(v||"Introuvable")])).join(""))}</details>
      <p>Les caches Nextflow contiennent des intermédiaires de calcul. Leur suppression empêche leur réutilisation. Les résultats publiés et les données sources sont conservés.</p>
      <div class="cacheRows">${data.rows.map(r=>{
        const run=home.jobs.find(j=>j.id===r.id),item=run&&byId(run.study_id);
        return `<div class="row"><span>${esc(item?.spec.name||r.id)}<small>${run?date(run.created):""}</small></span><strong>${size(r.size)}</strong><button data-clean="${r.id}">Nettoyer</button></div>`
      }).join("")||"Aucun cache disponible."}</div>`);
    const field=$("#studyFile");
    async function restore(file){
      if(!file)return;
      if(file.error)throw Error(file.error);
      if(file.size>8000000)throw Error("Fichier supérieur à 8 Mo.");
      const text=await nativeFiles.decode(file);
      const data=JSON.parse(text.replace(/^\uFEFF/,""));
      if(data?.format!=="oakley.experiment/1")throw Error("Copie d’expérience attendue. Les modèles s’ouvrent dans Pipeline.");
      const restored=await api("/api/studio/restore",data);
      if(!field.isConnected||!dialog.open)return;
      dialog.close();newStudy(restored);toast("Configuration restaurée. Vérifiez les fichiers et les contrastes.")
    }
    $("#restoreStudy").onclick=safely(async()=>{
      if(bridge)await restore(await bridge.postMessage({action:"pickExperiment"}));
      else field.click()
    });
    field.onchange=safely(async()=>{const file=field.files[0];field.value="";await restore(file)});
    dialog.querySelectorAll("[data-clean]").forEach(b=>b.onclick=()=>{
      const key=b.dataset.clean;
      b.textContent="Confirmer la suppression";b.className="danger";
      b.onclick=safely(async()=>{await task("storage/"+key+"/clean",{remove_work:key});if(dialog.open&&b.isConnected)await storage()})
    })
  }
  $("#diskManager").innerHTML=sym("layers")+"Stockage local";
  $("#diskManager").onclick=safely(storage);
  $("#quickFind").innerHTML=sym("search")+"<kbd>⌘ K</kbd>";
  $("#quickFind").onclick=()=>{
    if(!home||document.querySelector("dialog[open]"))return;
    open("Recherche globale",`<input type="search" id="findAll" placeholder="Projet, expérience, organisme ou exécution…" aria-label="Recherche globale"><div id="findResults"></div>`);
    const field=$("#findAll"),list=$("#findResults");
    field.oninput=()=>{
      const q=fold(field.value.trim());
      const rows=home.studies.map(s=>({id:s.id,title:s.spec.name,label:[s.spec.project,s.spec.organism,revisionLabel(s)].join(" · ")}));
      for(const j of home.jobs){
        const s=byId(j.study_id);
        rows.push({run:true,id:j.id,title:s.spec.name,label:[modes[j.options.mode],statusNames[j.status],date(j.created)].join(" · ")})
      }
      list.innerHTML=rows.filter(r=>fold([r.title,r.label,r.id].join(" ")).includes(q)).slice(0,60).map(r=>
        `<button data-${r.run?"job":"study"}="${esc(r.id)}">${sym(r.run?"run":"layers")}<span>${esc(r.title)}<small>${esc(r.label)}</small></span></button>`).join("")||"<p>Aucun résultat</p>"
    };
    list.onclick=ev=>{if(ev.target.closest("button"))dialog.close()};
    field.onkeydown=e=>{if(e.key==="Enter")list.querySelector("button")?.click()};
    field.oninput();field.focus()
  };
  document.addEventListener("keydown",e=>{
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==="k"){e.preventDefault();$("#quickFind").click()}
  });
  async function task(route,payload){
    const {id}=await api("/api/studio/"+route,payload);
    for(let delay=70;;delay=Math.min(600,delay*2)){
      await new Promise(resolve=>setTimeout(resolve,delay));
      const response=await api("/api/studio/tasks/"+id);
      if(response.done)return response.data
    }
  }
  function documentHTML(title,body){
    return `<!doctype html><html lang="fr"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
      <title>${esc(title)}</title><style>body{font:15px/1.5 system-ui;color:#19243e;margin:5% auto;max-width:980px;padding:20px}h1{line-height:1.2}
      table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:7px;border-bottom:1px solid #dfe4ee}
      svg{max-width:100%;height:auto}td{overflow-wrap:anywhere}tr,svg{break-inside:avoid}small{display:block;color:#546781}p{white-space:pre-wrap;overflow-wrap:anywhere}
      @media print{body{margin:0;padding:0}button{display:none}}</style><body><small>Oakley · RNA-seq · ${esc(new Date().toLocaleDateString("fr-FR"))}</small><h1>${esc(title)}</h1>${body}</body></html>`
  }
  const colors=["#4948ca","#00866a","#b45421","#af4083","#215993","#947616"];
  function plotGene(rows,gene){
    const groups=[...new Set(rows.map(r=>r.group))],max=Math.max(1,...rows.map(r=>Math.log2(1+r.value)));
    const width=Math.max(600,150*groups.length+70),y=v=>240-190*v/max;
    let svg=`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="300" viewBox="0 0 ${width} 300" font-family="system-ui" font-size="12" fill="#19243e"><rect width="100%" height="100%" fill="white"/><text x="54" y="21">${esc(gene)} · log₂(comptage normalisé par DESeq2 + 1)</text>`;
    for(let i=0;i<5;i++){
      const v=i*max/4;
      svg+=`<path stroke="#e1e6f0" d="M50 ${y(v)}H${width-10}"/><text x="42" y="${y(v)+4}" text-anchor="end">${v.toFixed(1)}</text>`
    }
    groups.forEach((g,i)=>{
      const x=50+(i+.5)*(width-60)/groups.length,color=colors[i%colors.length];
      const data=rows.filter(r=>r.group===g).sort((a,b)=>a.value-b.value);
      const values=data.map(r=>Math.log2(1+r.value));
      function q(p){
        const index=p*(values.length-1),lo=Math.floor(index);
        return values[lo]+(index-lo)*(values[Math.ceil(index)]-values[lo])
      }
      svg+=`<path stroke="${color}" d="M${x} ${y(q(0))} V${y(q(1))}"/>
        <rect x="${x-34}" width="68" y="${y(q(.75))}" height="${y(q(.25))-y(q(.75))}" fill="${color}" fill-opacity=".12" stroke="${color}"/>
        <path stroke="${color}" stroke-width="2" d="M${x-34} ${y(q(.5))}h68"/>
        <text x="${x}" y="265" text-anchor="middle">${esc(g.slice(0,18))}</text><text x="${x}" y="282" text-anchor="middle">n = ${data.length}</text>`;
      data.forEach((r,j)=>{
        svg+=`<circle cx="${x+(j%7-3)*6}" cy="${y(values[j])}" r="4" fill="${color}" stroke="white"><title>${esc(r.id)} · ${esc(r.batch)} · ${fmt(r.value)}</title></circle>`
      })
    });
    return svg+"</svg>"
  }
  function results(body,c){
    const id=job.id,idx=contrast,stats=detail.stats,study=selected.spec;
    let available=[];
    const top=c.top?.[0]?.gene_id||"";
    body.innerHTML=`<div class="labHead"><span>${esc(stats.method||"DESeq2")} · ${esc(c.label)}</span>
      <button id="makeReport">${sym("document")} Composer le rapport</button></div>
      <section class="panel"><h2>Expression par groupe</h2>
      <div class="row geneTools"><input id="geneKey" aria-label="Identifiant du gène" value="${esc(top)}" placeholder="Identifiant du gène">
      <button id="showExpression" class="primary">Tracer</button><button id="bookmark">${sym("pin")} Épingler</button><button id="saveSvg" hidden>${download} SVG</button></div>
      <div class="row" id="bookmarks"></div><div id="genePlot" class="scroll"></div>
      <small>Vue descriptive · log₂(comptage normalisé par DESeq2 + 1), sans ajustement des covariables. Chaque point représente un échantillon. La boîte couvre les quartiles, le trait indique la médiane et les extrémités indiquent le minimum et le maximum. Le modèle différentiel utilisé est ${esc(stats.method||"DESeq2")}.</small></section>
      ${stats.pca?.length?'<section class="panel" id="projection"></section>':""}
      <section class="panel" id="compareBox"><div class="row spread"><h2>Comparer les exécutions</h2><button id="refreshChoices">Actualiser la liste</button></div>
      <p>La série S1 correspond à cette analyse. Choisissez jusqu’à trois autres résultats compatibles, dans le même sens de contraste.</p>
      <div id="compareChoices"></div>
      <div class="row geneTools" id="compareControls">${input("cutoff","p ajustée < ",job.options.alpha,'type="number" step="any" min="0" max="1"')}
        ${input("effect","|log₂FC| ≥",0,'type="number" step=".1" min="0"')}<button class="primary" id="compareRuns">Comparer</button></div>
      <div id="compared"></div></section>`;
    const output=$("#genePlot"),bookmarks=$("#bookmarks"),key=$("#geneKey"),svgButton=$("#saveSvg");
    let chart="",plotted="",sequence=0,comparisonRevision=0;
    const choices=$("#compareChoices"),controls=$("#compareControls");
    function loadChoices(library){
      const selected=new Map(available.filter(j=>$("#use"+j.id).checked).map(j=>[j.id,value("contrast"+j.id)]));
      available=library.jobs.filter(j=>j.id!==id&&j.status==="completed"&&j.options.mode==="de");
      const studies=new Map(library.studies.map(s=>[s.id,s.spec]));
      choices.innerHTML=available.map(j=>{
        const s=studies.get(j.study_id);
        const info=[s.name,date(j.created),j.id.slice(0,6),j.options.pipeline?.method||s.analysis?.method||"DESeq2"];
        return `<div class="row">${check("use"+j.id,info.join(" · "),selected.has(j.id))}
          <select id="contrast${j.id}" aria-label="Contraste de ${esc(s.name)}">${s.contrasts.map((x,i)=>
            `<option value="${i+1}" ${+selected.get(j.id)===i+1?"selected":""}>${esc(x.case)} vs ${esc(x.control)}</option>`).join("")}</select></div>`
      }).join("")||note("Il faut une autre analyse différentielle terminée.");
      controls.hidden=!available.length
    }
    loadChoices(home);
    $("#refreshChoices").onclick=safely(async()=>{
      const library=await api("/api/home");
      if(!choices.isConnected)return;
      loadChoices(library);
      toast("Liste des analyses terminées actualisée.")
    });
    function pins(){
      bookmarks.innerHTML=(resultState.pins||[]).map(g=>`<button>${esc(g)}</button>`).join("");
      bookmarks.querySelectorAll("button").forEach(b=>b.onclick=()=>{key.value=b.textContent;draw()})
    }
    async function draw(){
      const gene=key.value.trim(),stamp=++sequence;
      svgButton.hidden=true;$("#bookmark").disabled=true;
      output.textContent="Lecture de la matrice…";chart="";
      try{
        const rows=await task("expression",{id,gene});
        if(!output.isConnected||stamp!==sequence)return;
        plotted=gene;chart=plotGene(rows,gene);output.innerHTML=chart;
        svgButton.hidden=false;$("#bookmark").disabled=false;
        $("#bookmark").textContent=(resultState.pins||[]).includes(gene)?"Désépingler":"Épingler"
      }catch(e){if(stamp===sequence)output.innerHTML=note(e.message,"warn")}
    }
    $("#showExpression").onclick=draw;
    key.onkeydown=e=>{if(e.key==="Enter")draw()};
    key.oninput=()=>{sequence++;chart="";output.replaceChildren();svgButton.hidden=true;$("#bookmark").disabled=true};
    svgButton.onclick=safely(()=>downloadText("oakley-plot.svg",chart));
    $("#bookmark").onclick=()=>{
      const list=new Set(resultState.pins||[]);
      if(list.has(plotted))list.delete(plotted);else list.add(plotted);
      resultState.pins=[...list];rememberResults();pins();
      $("#bookmark").textContent=list.has(plotted)?"Désépingler":"Épingler"
    };
    const missing=["results/design.json","results/analysis/normalized.tsv"].filter(name=>!detail.files.some(f=>f.name===name));
    if(missing.length){
      output.innerHTML=note(say("Expression par groupe indisponible. Fichiers absents de cette archive","Group expression unavailable. Files missing from this archive")+" · "+missing.join(", "),"warn");
      key.disabled=$("#showExpression").disabled=$("#bookmark").disabled=true
    }else{
      pins();if(top)draw();else key.oninput()
    }
    if($("#projection"))projection(stats);
    $("#compareBox").oninput=e=>{if(!e.target.closest("#compared")){comparisonRevision++;$("#compared").replaceChildren()}};
    $("#compareRuns").onclick=safely(async()=>{
      const stamp=++comparisonRevision,box=$("#compared");
      const runs=[{id,contrast:idx},...available.filter(j=>$("#use"+j.id).checked).map(j=>({id:j.id,contrast:+value("contrast"+j.id)}))];
      if(runs.length<2||runs.length>4){box.innerHTML=note("Sélectionnez une à trois autres analyses.","warn");return}
      box.textContent="Lecture des tableaux…";
      try{
        if(!value("effect")||!value("cutoff")||+value("effect")<0||!(+value("cutoff")>0&&+value("cutoff")<1))
          throw Error("La p ajustée doit être entre 0 et 1 exclus et le seuil d’effet positif ou nul.");
        const data=await task("compare",{runs,alpha:+value("cutoff"),effect:+value("effect")});
        if(box.isConnected&&stamp===comparisonRevision)comparisonTable(box,data,{safely,downloadText,documentHTML})
      }catch(e){if(stamp===comparisonRevision)box.innerHTML=note(e.message,"warn")}
    });
    $("#makeReport").onclick=()=>{
      const config=job.options,functional=resultState.functions?.[idx];
      open("Composer le rapport",`<div class="grid">${input("author","Auteur")}${input("institute","Affiliation")}</div>
        <p>${esc(study.name)} · ${esc(c.label)}</p>${check("methods","Méthodes et paramètres",true)}
        ${check("topTable","Premiers gènes du tableau",true)}${chart?check("includePlot","Expression · "+plotted,true):""}
        ${functional?.term?check("includeFunctional","Figure fonctionnelle · "+functional.term,true):""}
        <label>Commentaires<textarea id="comments" rows="4" maxlength="4000"></textarea></label>
        <p>Avant diffusion, relisez les identifiants, les commentaires et la provenance. Imprimez le HTML pour obtenir un PDF.</p><button class="primary" id="exportCustom">${download} Télécharger le rapport HTML</button>`);
      $("#exportCustom").onclick=safely(async()=>{
        const intro=`<p>${esc(value("author"))} · ${esc(value("institute"))}</p><p>${esc(study.organism)} · ${esc(c.label)}</p>
          <h2>Résultats</h2><p>${num(c.tested)} gènes avec p ajustée. Au seuil de ${threshold(config.alpha)}, ${num(c.up)} en hausse et ${num(c.down)} en baisse.</p>`;
        const methods=$("#methods").checked?`<h2>Méthodes</h2><p>${esc(stats.method||"DESeq2")} · ${esc(stats.design)} · ${esc(study.provenance)}</p>
          <p>${esc(study.genome_version)} ${esc(study.annotation_version)}</p><p>${esc(JSON.stringify(detail.run?.versions))}</p>
          <p>${esc(JSON.stringify(config))}</p>`:"";
        const genes=$("#topTable").checked?table(["Gène","log₂FC","p ajustée"],(c.top||[]).map(r=>tr([esc(r.gene_id),fmt(r.log2FoldChange),adjusted(r.padj)])).join("")):"";
        const warnings=[...new Set([detail.run?.warnings,stats.warnings].flat().filter(Boolean))];
        const appendix=warnings.map(x=>`<p>${esc(x)}</p>`).join("")+`<p>Commentaires · ${esc(value("comments"))}</p><small>Exécution ${id} · contraste ${idx} · analysis/DEG-${idx}.tsv</small>`;
        let plots=$("#includePlot")?.checked?chart:"";
        if($("#includeFunctional")?.checked){
          const data=await task("functional",{id,view:functional});
          if(!data.svg)throw Error("Figure indisponible. Modifiez la sélection ou décochez la figure.");
          plots+=`<h2>Analyse fonctionnelle</h2><p>${esc(study.collection)} · ${esc(data.term)}</p>${data.svg}`+
            data.warnings.map(x=>`<p>${esc(x)}</p>`).join("")
        }
        return downloadText("oakley-report.html",documentHTML(study.name,intro+methods+genes+plots+appendix))
      })
    }
  }
  function projection(stats){
    const points=stats.pca,groups=[...new Set(points.map(p=>p.group))];
    const third=points.every(p=>Number.isFinite(p.pc3));
    const radius=points.reduce((r,p)=>Math.max(r,Math.hypot(p.pc1,p.pc2,p.pc3||0)),1e-9);
    const host=$("#projection");
    host.innerHTML=`<div class="row spread"><h2>Projection des échantillons</h2><button id="savePCA">${download} SVG</button></div>
      <p>ACP descriptive · log₂(comptages normalisés par DESeq2 + 1), sans ajustement des covariables. Un point isolé mérite une vérification des métadonnées et du contrôle qualité.</p>
      <div id="pcaCanvas"></div>
      <div class="row geneTools">${third?'<label>Rotation <input type="range" min="-180" max="180" value="0" id="yaw"></label><label>Inclinaison <input type="range" min="-90" max="90" value="0" id="pitch"></label><button id="resetPCA">PC1 × PC2</button>':"<small>Deux composantes disponibles dans cette exécution.</small>"}
      ${check("pointLabels","Identifiants",points.length<=12)}</div>`;
    const canvas=$("#pcaCanvas");
    function paint(){
      const a=Number(value("yaw"))*Math.PI/180,b=Number(value("pitch"))*Math.PI/180;
      function map(x,y,z){
        const u=x*Math.cos(a)-z*Math.sin(a),v=z*Math.cos(a)+x*Math.sin(a);
        return [355+151*u/radius,187-151*(y*Math.cos(b)-v*Math.sin(b))/radius,v*Math.cos(b)+y*Math.sin(b)]
      }
      const axes=[[radius,0,0],[0,radius,0]];
      if(third)axes.push([0,0,radius]);
      const labels=[...(stats.variance||[]),stats.variance3];
      let svg=`<svg xmlns="http://www.w3.org/2000/svg" width="720" height="${390+22*groups.length}" viewBox="0 0 720 ${390+22*groups.length}" font-family="system-ui" font-size="12" fill="#19243e"><rect width="100%" height="100%" fill="white"/>`;
      axes.forEach((v,i)=>{
        const [x,y]=map(...v),[x2,y2]=map(...v.map(t=>-t));
        if(Math.hypot(x-x2,y-y2)<50)return;
        svg+=`<path d="M${x2} ${y2}L${x} ${y}" stroke="#c0cbdf" stroke-dasharray="4 3"/><text x="${x}" y="${y-10}">PC${i+1} · ${num(labels[i])} %</text>`
      });
      const projected=points.map(p=>[p,...map(p.pc1,p.pc2,p.pc3||0)]).sort((a,b)=>a[3]-b[3]);
      for(const [p,x,y,z] of projected){
        svg+=`<circle cx="${x}" cy="${y}" r="${6+2*z/radius}" fill="${colors[groups.indexOf(p.group)%colors.length]}" stroke="#fff"><title>${esc(p.sample)} · ${esc(p.group)} · ${fmt(p.pc1)}, ${fmt(p.pc2)}${third?", "+fmt(p.pc3):""}</title></circle>`;
        if($("#pointLabels").checked)svg+=`<text x="${x+9}" y="${y+4}">${esc(p.sample)}</text>`
      }
      groups.forEach((group,i)=>{
        svg+=`<circle cx="60" cy="${385+i*22}" r="5" fill="${colors[i%colors.length]}"/><text x="74" y="${389+i*22}">${esc(group)}</text>`
      });
      canvas.innerHTML=svg+"</svg>"
    }
    host.oninput=paint;
    if(third)$("#resetPCA").onclick=()=>{$("#pitch").value=$("#yaw").value=0;paint()};
    $("#savePCA").onclick=safely(()=>downloadText("oakley-plot.svg",canvas.innerHTML));
    paint()
  }
  const exportStudy=id=>safely(async()=>{
    const data=await api("/api/studies/"+id+"/copy");
    await downloadText("oakley-experiment.json",JSON.stringify(data,null,2))
  });
  return {inputs,balance,models,space,results,exportStudy,task,downloadText}
})();
