"use strict";
// Resource imports are separate from the calculation queue. Poll only while visible.
let catalog={items:[],libraries:[],species:{}};
const kinds={geo:"GEO",reads:"SRA / ENA",reference:"Ensembl",pathways:"GO et voies",string:"STRING"};
const listOf=v=>v.trim().split(/[,\s]+/).filter(Boolean);
const asItems=values=>Object.fromEntries(values.map(v=>[v,v.replaceAll("_"," ")]));
// Retain draft fields in memory for this Resources visit. Consent is never restored.
function resourceForm(kind,study=null,fields={}){
  if(kind!=="string")study=null;
  const node=$("#resourceForm");
  node.innerHTML={
    geo:`<h2>Matrice publique GEO</h2><p>Table de comptages entiers fournie en supplément d’une série. Confirmez sa provenance avant l’analyse.</p>
         <div class="grid">${input("accession","Série GEO","","placeholder='GSE…'")}${input("filename","Nom du fichier si plusieurs matrices")}</div>`,
    reads:`<h2>Lectures publiques</h2><p>Indiquez les runs SRR, ERR ou DRR séparés par des espaces. Les FASTQ publics transitent par HTTP depuis ENA. Les tailles et empreintes MD5 sont vérifiées avec les métadonnées obtenues par HTTPS.</p>
         ${input("accession","Identifiants de runs","","placeholder='SRR… ERR…'")}`,
    reference:`<h2>Référence Ensembl</h2><p>Choisissez une version commune aux fichiers. Un grand génome peut dépasser la capacité locale de STAR.</p>
         <div class="grid">${select("accession","Organisme",asItems(Object.keys(catalog.species)),"drosophila_melanogaster")}
         ${input("release","Version Ensembl",113,'type="number" min="110" max="116"')}</div>
         ${check("annotationOnly","Annotation GTF sans génome FASTA",false)}${check("cdna","Inclure les transcrits FASTA pour Salmon",false)}`,
    pathways:`<h2>Collections d’enrichissement</h2><p>Collections de symboles humains au format GMT distribuées par Enrichr. Vérifiez l’espèce et les identifiants avant utilisation.</p>
         ${select("accession","Collection",asItems(catalog.libraries))}`,
    string:`<h2>Associations protéiques STRING</h2><p>Les arêtes indiquent des associations fonctionnelles ou physiques. Le score exprime le niveau de confiance.</p>
         ${input("accession","Symboles ou identifiants séparés par des espaces","","placeholder='TP53 MDM2 CDK2'")}
         ${study?note("Organisme de l’expérience · "+study.spec.organism+(study.taxon?"":" · Taxon inconnu, précisez-le avant envoi."),study.taxon?"":"warn"):""}
         <div class="grid">${input("species","Identifiant taxonomique NCBI",study?.taxon||"", 'type="number" min="1" '+(study?.taxon?"readonly":""))}
         ${input("score","Score minimal de 0 à 1 000",700,'type="number" min="0" max="1000"')}</div>
         <small id="stringCount" role="status"></small><div id="stringPreview" role="region" aria-label="Liste avant envoi" tabindex="0" class="break"></div>
         ${check("consent","J’autorise l’envoi de ces identifiants à STRING.",false)}`
  }[kind]+`<div class="row spread footer"><small>${num(home.free)} Gio disponibles sur ce Mac</small><button class="primary" id="retrieve">${kind==="string"?"Interroger STRING":"Télécharger"}</button></div>`;
  document.querySelectorAll("[data-kind]").forEach(el=>el.classList.toggle("selected",el.dataset.kind===kind));
  for(const field of node.querySelectorAll("input,select")){
    if(field.id==="consent"||field.readOnly||!Object.hasOwn(fields,field.id))continue;
    if(field.type==="checkbox")field.checked=fields[field.id];
    else field.value=fields[field.id]
  }
  const button=$("#retrieve"),consent=$("#consent");
  let pending=false;
  if(kind==="string"){
    const ready=()=>{
      if(!consent.isConnected)return;
      const ids=[...new Set(listOf(value("accession")))];
      const valid=ids.length>=2&&ids.length<=100&&ids.every(id=>/^[\p{L}\p{N}_.-]{1,80}$/u.test(id));
      $("#stringCount").textContent=ids.length+" identifiant"+(ids.length===1?"":"s")+" distinct"+(ids.length===1?"":"s")+
        (valid?" · vérifiez la liste avant envoi":" · 2 à 100 requis, lettres, chiffres, point, tiret ou _");
      $("#stringPreview").textContent=ids.length<=100?ids.join(" · "):"";
      consent.disabled=pending||!valid||!(+value("species")>0)||!$("#species").checkValidity()||!value("score")||!$("#score").checkValidity();
      button.disabled=consent.disabled||!consent.checked
    };
    $("#consent").onchange=ready;
    for(const id of ["species","accession","score"])$("#"+id).oninput=()=>{
      $("#consent").checked=false;
      ready()
    };
    ready()
  }
  $("#retrieve").onclick=async ev=>{
    pending=true;button.disabled=true;
    try{
      const payload={kind,accession:value("accession")};
      if(kind==="geo")payload.filename=value("filename");
      if(kind==="reference")Object.assign(payload,{release:+value("release"),cdna:$("#cdna").checked,annotation_only:$("#annotationOnly").checked});
      if(kind==="string")Object.assign(payload,{organism:study?.spec.organism||"",species:+value("species"),score:+value("score"),consent:$("#consent").checked});
      if(consent){consent.checked=false;consent.onchange()}
      await api("/api/resources",payload);
      if(view==="resources")await updateCatalog();
    }catch(error){
      if(button.isConnected)toast(error.message)
    }finally{
      pending=false;
      if(consent)consent.onchange();else button.disabled=false
    }
  }
}
function resourceTitle(item){
  const r=item.request;
  if(r.kind==="string")return "STRING · "+r.accession.split(" ").length+" identifiants";
  return r.accession.replaceAll("_"," ")+(r.kind==="reference"?` · Ensembl ${r.release}${r.annotation_only?" · GTF":""}${r.cdna?" + ADNc":""}`:"")
}
async function updateCatalog(){
  const version=epoch;
  catalog=await api("/api/resources");
  if(epoch!==version||view!=="resources")return;
  clearTimeout(timer);
  $("#downloads").innerHTML=catalog.items.map(item=>{
    const r=item.request;
    return `<article class="asset"><div class="row spread"><h3>${esc(resourceTitle(item))}</h3>${badge(item.state)}</div>
       <small>${kinds[r.kind]} · ${date(item.created)}</small>
       ${active(item.state)?`<p>${esc(item.progress?.[0])} · ${num(Math.floor((item.bytes||0)/2**20))} Mio</p><button class="flat" data-stop="${item.id}">Annuler le téléchargement</button>`:""}
       ${item.error?note(item.error,"error"):""}
       ${item.state==="completed"?`<div class="tools">
       ${item.samples?`<button data-sheet="${item.id}">Définir les groupes</button>`:""}
       ${item.edges?`<button data-network="${item.id}">Voir le réseau</button>`:""}
       ${item.files.annotation||item.files.gmt?'<small>Disponible dans Nouvelle expérience</small>':""}
       </div><details><summary>Fichiers et provenance</summary><pre>${esc(JSON.stringify({fichiers:item.files,sources:item.sources,sha256:item.hashes},null,2))}</pre></details>`:""}</article>`
  }).join("")||'<p class="quiet">Les téléchargements apparaîtront ici.</p>';
  if(catalog.items.some(i=>active(i.state)))timer=setTimeout(updateCatalog,2500)
}
async function showResources(kind="geo",genes="",study=null){
  origin="resources";switchTo("resources","Ressources");
  page.innerHTML=`<div class="tabs">${Object.entries(kinds).map(([k,label])=>`<button data-kind="${k}">${label}</button>`).join("")}</div>
    <div class="resources"><div><section class="panel" id="resourceForm"></section><div id="resourceDetail"></div></div>
    <section class="panel"><h2>Bibliothèque locale</h2><div id="downloads"></div></section></div>`;
  await updateCatalog();
  if(view!=="resources")return;
  const drafts=new Map();
  if(genes)drafts.set(kind,{accession:genes});
  resourceForm(kind,study,drafts.get(kind));
  page.onclick=ev=>{
    if(view!=="resources")return;
    const d=ev.target.closest("button")?.dataset;
    if(!d)return;
    if(d.stop)api("/api/resources/"+d.stop+"/cancel",{}).then(()=>toast("Annulation demandée."));
    if(d.kind&&d.kind!==kind){
      const fields={};
      for(const field of document.querySelectorAll("#resourceForm input,#resourceForm select")){
        if(field.id!=="consent")fields[field.id]=field.type==="checkbox"?field.checked:field.value
      }
      drafts.set(kind,fields);kind=d.kind;
      resourceForm(kind,study,drafts.get(kind));$("#resourceDetail").innerHTML=""
    }
    if(d.sheet||d.network){
      const item=catalog.items.find(i=>i.id===(d.sheet||d.network));
      if(d.sheet)editSheet(item);else showNetwork(item);
      $("#resourceDetail").scrollIntoView({block:"start"})
    }
  }
}
function editSheet(item){
  const ids=Object.keys(item.samples);
  $("#resourceDetail").innerHTML=`<section class="panel"><h2>Plan des échantillons</h2>
  <p>Les groupes et les réplicats biologiques sont à confirmer pour chaque échantillon.</p>
  <div id="assignments">${table(["Échantillon","Groupe","Réplicat","Batch"],ids.map(name=>tr([esc(name),...["Groupe","Réplicat","Batch"].map(k=>`<input aria-label="${k} · ${esc(name)}">`)])).join(""))}</div>
  <button id="useSamples" class="primary">Préparer l’expérience</button></section>`;
  $("#useSamples").onclick=async()=>{
    const rows=[...document.querySelectorAll("#assignments tbody tr")];
    const data=Object.fromEntries(rows.map((row,i)=>[ids[i],[...row.querySelectorAll("input")].map(e=>e.value.trim())]));
    const meta=await api("/api/resources/"+item.id+"/sheet",data);
    if(view==="resources")newStudy({...meta,...item.files,source:item.files.matrix?"matrix":"fastq",
      name:item.request.accession,project:kinds[item.request.kind],organism:item.organism,
      provenance:item.request.accession+" · "+item.sources[item.sources.length-1]})
  }
}
function showNetwork(item){
  const container=$("#resourceDetail");
  const nodes=[...new Set(item.edges.flatMap(e=>e.slice(0,2)))];
  const pos=new Map(nodes.map((n,i)=>[n,[260+177*Math.cos(i*2*Math.PI/nodes.length),220+177*Math.sin(i*2*Math.PI/nodes.length)]]));
  const graph=nodes.length&&nodes.length<=40?`<svg viewBox="0 0 520 440" class="network" role="img" aria-label="Associations STRING">
    ${item.edges.map(([a,b,s])=>`<line x1="${pos.get(a)[0]}" y1="${pos.get(a)[1]}" x2="${pos.get(b)[0]}" y2="${pos.get(b)[1]}" stroke="#8394c0" stroke-width="${s*3}"><title>${esc(a)} — ${esc(b)} · ${s}</title></line>`).join("")}
    ${nodes.map(name=>`<g transform="translate(${pos.get(name).join(" ")})"><circle r="7" fill="#5147c6"/><text y="-12" text-anchor="middle" fill="#253957">${esc(name)}</text></g>`).join("")}</svg>`:"";
  container.innerHTML=`<section class="panel"><h2>${item.mapped} identifiants reconnus</h2><p>${item.edges.length} associations au seuil de ${item.request.score} / 1 000</p>${graph}
    <button id="saveNetwork">${download}Exporter le réseau TSV</button>
    <div class="sampleCheck">${table(["Protéine A","Protéine B","Score"],item.edges.map(([a,b,s])=>tr([esc(a),esc(b),num(s)])).join(""))}</div></section>`;
  $("#saveNetwork").onclick=()=>save("STRING-network.tsv","/api/resources/"+item.id+"/file")
}
function chooseCached(key,label,items,onChange){
  const holder=$("#"+key);
  if(!holder||!items.length)return;
  holder.innerHTML=select(key+"Select",label,Object.fromEntries([["","Fichier local"],...items.map(r=>[r.id,resourceTitle(r)])]));
  holder.querySelector("select").onchange=ev=>{
    const item=items.find(r=>r.id===ev.target.value);
    if(item)onChange(item)
  }
}
async function attachCatalog(){
  const version=epoch;
  catalog=await api("/api/resources");
  if(epoch!==version||view!=="form")return;
  const items=catalog.items.filter(r=>r.state==="completed");
  const set=(key,v)=>{if($("#"+key))$("#"+key).value=v||""};
  const source=value("source");
  chooseCached("cachedRef","Référence téléchargée",items.filter(r=>r.files.annotation&&(source==="matrix"||r.files.fasta)),r=>{
    set("organism",r.organism);set("genome_version",r.assembly);set("annotation_version",r.version);
    for(const k of ["annotation","fasta","transcriptome"])set(k,r.files[k]);
    set("gene_map",r.files.annotation);
  });
  chooseCached("cachedSets","Collection téléchargée",items.filter(r=>r.files.gmt),r=>{
    set("gmt",r.files.gmt);set("collection",r.request.accession);$("#symbols").checked=true;
  })
}


function advancedInputs(s,src){
  const a=s.analysis||{};
  if(src==="bam")return "";
  return `<div class="wide" id="cachedRef"></div>${src==="matrix"?
      pick("gene_map","Annotation facultative · GTF ou TSV gene_id, symbol",a.gene_map):
      `${select("quantifier","Quantification",{featureCounts:"STAR + featureCounts",Salmon:"Salmon + tximport"},a.quantifier)}
        <div class="wide" id="cdnaBox">${pick("transcriptome","Transcrits FASTA compatibles avec le GTF · requis uniquement pour Salmon",a.transcriptome)}</div>`}`
}
function analysisForm(s,count){
  const a=s.analysis||{};
  const salmon=value("quantifier")==="Salmon";
  return `<div class="panel analysisOptions"><h2>Modules d’analyse</h2>
    <div class="grid">
    ${select("method","Expression différentielle",salmon?{DESeq2:"DESeq2 via tximport"}:{DESeq2:"DESeq2",edgeR:"edgeR · quasi-vraisemblance","limma-voom":"limma-voom"},a.method)}
    ${check("pdf","Générer le rapport PDF avec Chrome",a.pdf??true)}
    </div>
    <details ${a.factors?.length||a.numeric?.length?"open":""}><summary>Covariables et interaction</summary>
      <p>Indiquez les colonnes du CSV, séparées par une virgule. Pour un plan apparié, utilisez par exemple cov_patient comme facteur. Les variables numériques sont centrées et réduites.</p>
      <div class="grid">${input("factors","Facteurs",a.factors?.join(", "),'placeholder="tissue, cov_patient"')}
        ${input("numeric","Variables numériques",a.numeric?.join(", "),'placeholder="dose, cov_age"')}
        ${input("interaction","Interaction du groupe avec un facteur",a.interaction,'placeholder="tissue"')}
        ${input("level","Niveau où comparer les groupes",a.level,'placeholder="Valeur exacte du CSV"')}</div>
    </details>
    <details ${s.gmt?"open":""}><summary>Enrichissement et GSEA</summary>
      <p>Utilisez une collection locale ou téléchargez GO, KEGG ou Reactome depuis Ressources.</p>
      <div class="grid"><div class="wide" id="cachedSets"></div>${pick("gmt","Ensembles au format GMT",s.gmt)}${input("collection","Collection et version",s.collection)}</div>
      ${check("symbols","Utiliser les symboles annotés pour les ensembles",a.symbols)}
      ${check("gsea","Ajouter GSEA sur les statistiques signées (fgsea)",a.gsea)}
    </details>
    <details ${a.splicing||a.wgcna?"open":""}><summary>Épissage et coexpression</summary>
      ${check("splicing","Tester l’utilisation différentielle des exons avec limma diffSplice",a.splicing)}
      <p>${salmon||value("source")==="matrix"?"Table de comptages exoniques requise.":"Sans table, les comptages seront produits à partir des alignements et du GTF."} Colonnes attendues dans le TSV — gene_id, exon_id puis les échantillons dans l’ordre du modèle.</p>
      ${pick("exon_table","Comptages par exon · TSV",a.exon_table)}
      ${check("wgcna","Construire les modules de coexpression WGCNA",count>=15&&a.wgcna)}
      <p>${count<15?"WGCNA indisponible sur ce jeu. Oakley demande au moins 15 échantillons.":"Réseau signé limité aux 2 000 gènes les plus variables. Vérifiez le choix de la puissance."}</p>
      ${input("power","Puissance WGCNA",a.power||6,'type="number" min="1" max="30"')}
    </details></div>`
}
function analysisSpec(){
  const checked=id=>!!$("#"+id)?.checked;
  return {method:value("method")||"DESeq2",quantifier:value("quantifier")||"featureCounts",
    transcriptome:value("transcriptome"),
    gene_map:value("gene_map"),pdf:$("#pdf")?.checked??true,
    factors:listOf(value("factors")),numeric:listOf(value("numeric")),interaction:value("interaction"),level:value("level"),
    wgcna:checked("wgcna"),power:+value("power")||6,splicing:checked("splicing"),exon_table:value("exon_table"),
    gsea:checked("gsea"),symbols:checked("symbols")}
}
function extraTables(stats,c,metrics){
  function show(title,rows){
    if(!rows?.length)return "";
    const keys=Object.keys(rows[0]);
    return `<div class="panel"><h2>${title}</h2>${table(keys,rows.map(r=>tr(keys.map(k=>typeof r[k]==="number"?numOrExp(r[k]):esc(r[k])))).join(""))}</div>`
  }
  const numOrExp=x=>Number.isInteger(x)?num(x):fmt(x);
  return (stats?.annotated!=null?`<p class="context">${num(stats.annotated)} gènes associés à un symbole · table genes.tsv</p>`:"")+
    show("Estimation Salmon",Object.entries(metrics.salmon||{}).map(([id,v])=>({id,...v})))+
    show("GSEA · enrichissement par rang",c?.gsea)+show("Utilisation différentielle des exons",c?.splicing)+
    show("Modules WGCNA · gris pour les gènes non classés",stats?.modules)+
    show("Coexpression · liens intramodulaires les plus forts",stats?.network)
}
function interactivePlot(el,svg){
  const tools=document.createElement("div");
  tools.className="plotTools";
  const volcano=el.dataset.figure.startsWith("volcano");
  const pca=el.dataset.figure==="pca";
  tools.innerHTML=`<label>Zoom <input type="range" min="100" max="350" value="100" step="25"></label>
    <select aria-label="Palette"><option value="source">Couleurs d’origine</option><option value="alternate">Orange et turquoise</option></select>
    ${volcano?'<label class="check"><input type="checkbox">Masquer les points hors seuil</label>':""}
    <button class="flat">Réinitialiser</button>
    <output>Survolez un élément pour lire sa valeur.</output>`;
  el.before(tools);
  el.classList.add("interactive");
  const slider=tools.querySelector("input[type=range]"),palette=tools.querySelector("select"),only=tools.querySelector("input[type=checkbox]");
  const marks=[...svg.querySelectorAll("circle,rect")];
  const colors=[...new Set(marks.map(m=>m.getAttribute("fill")))];
  const alternate=["#006f72","#ce5f09","#80559c","#2a5ca9","#996328"];
  const legend=el.closest(".panel").querySelector("p");
  const count=el.parentElement.querySelector(".plotCount");
  const renderedHits=volcano?marks.filter(m=>m.localName==="circle"&&m.getAttribute("fill")!=="#a5b5c4").length:0;
  const apply=()=>{
    tools.querySelector("output").textContent="Survolez un élément pour lire sa valeur.";
    const alt=palette.value==="alternate";
    if(volcano){
      legend.textContent=(alt?"Orange · hausse, turquoise · baisse.":"Rouge · hausse, bleu · baisse.")+
        (only.checked?"":" Gris · hors seuil. Seuls les points hors seuil peuvent être échantillonnés.");
      if(count)count.textContent=only.checked
        ?num(renderedHits)+" gènes significatifs affichés sur "+num(+svg.dataset.hits)
        :svg.getAttribute("aria-label")
    }else if(!pca){
      legend.textContent="Gènes les plus variables, centrés et réduits par ligne. "+
        (alt?"Turquoise · faible, orange · élevé.":"Bleu · faible, rouge · élevé.")
    }
    svg.style.maxWidth="none";svg.style.width=slider.value+"%";
    marks.forEach(m=>{
      const color=m.getAttribute("fill");
      m.style.fill=palette.value==="source"?"":(pca?alternate[colors.indexOf(color)%5]:({"#2855aa":"#006f72","#ce5349":"#ce5f09"}[color]||color));
      m.style.display=only?.checked&&color==="#a5b5c4"?"none":""
    })
  };
  const key=el.dataset.figure,saved=resultState.figures[key];
  if(saved){
    slider.value=saved.zoom;palette.value=saved.palette;
    if(only)only.checked=saved.only
  }
  function rememberPlot(){
    resultState.figures[key]={zoom:slider.value,palette:palette.value,only:!!only?.checked};
    rememberResults()
  }
  apply();
  palette.onchange=()=>{apply();rememberPlot()};
  if(only){
    only.onchange=palette.onchange;
    const show=document.createElement("button");
    show.className="flat";show.id="viewHits";
    show.textContent=say("Voir les lignes sous le seuil","View rows below threshold");
    show.onclick=()=>showGeneMatches("",true);
    tools.querySelector("output").before(show)
  }
  slider.oninput=()=>{svg.style.maxWidth="none";svg.style.width=slider.value+"%";rememberPlot()};
  tools.querySelector("button").onclick=()=>{slider.value=100;palette.selectedIndex=0;if(only)only.checked=false;apply();rememberPlot()};
  svg.onmouseover=event=>{
    const title=event.target.querySelector("title")?.textContent;
    if(title)tools.querySelector("output").textContent=title
  };
  if(volcano)svg.onclick=event=>{
    const gene=event.target.closest("circle")?.querySelector("title")?.textContent.split(" · log2FC ")[0];
    if(gene)showGeneMatches(gene,only.checked)
  }
}
