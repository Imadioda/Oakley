"use strict";

function functionalPanel(body,run,record,index){
  const has=name=>record.files.some(f=>f.name===`results/analysis/${name}-${index}.tsv`);
  const modes={
    ...(has("enrichment")?{dot:"Nuage de points · ORA"}:{}),
    ...(has("gsea")?{bars:"Barres divergentes · NES",curve:"Courbe GSEA"}:{}),
    heat:"Carte thermique",network:"Réseau gènes et fonctions",map:"Carte des voies",chord:"Diagramme en cordes"
  };
  if(!has("enrichment")&&!has("gsea")){
    body.innerHTML=note("Aucun tableau d’enrichissement pour ce contraste.","warn");return
  }
  const sources={...(has("enrichment")?{ora:"Surreprésentation"}:{}),...(has("gsea")?{gsea:"GSEA"}:{})};
  const saved=resultState.functions?.[index]||{};
  const palette={positive:"#b74452",negative:"#2855aa"};
  const cfg={contrast:index,mode:"dot",source:Object.keys(sources)[0],limit:10,threshold:run.options.alpha,
    min_size:1,min_nes:0,search:"",term:"",...palette,legend:true,...saved};
  if(!Object.hasOwn(modes,cfg.mode))cfg.mode=Object.keys(modes)[0];
  const hints={
    dot:"Chaque point représente une fonction. Sa surface indique le nombre de gènes retenus. Les termes les plus significatifs se situent à droite. L’ORA réunit les deux sens de variation.",
    bars:"Un NES positif indique un enrichissement du côté du groupe étudié. Un NES négatif correspond au groupe de référence. Le signe seul ne démontre pas l’activation ou l’inhibition d’une voie.",
    curve:"Les traits repèrent les membres de la voie dans le classement. La courbe montre le score cumulé pondéré. ES, NES et p ajustée proviennent du tableau fgsea.",
    heat:"Comptages normalisés par DESeq2 puis transformés en log₂(x + 1). Les lignes montrent les membres de la voie, en priorité le noyau GSEA puis les plus fortes statistiques en valeur absolue. La couleur compare les échantillons au sein de chaque ligne, sans correction de lot.",
    network:"Chaque lien relie un gène à un ensemble dont il fait partie. Le graphique privilégie les membres communs. Les couleurs indiquent le signe du log₂FC.",
    map:"Chaque cercle représente une voie. L’épaisseur du lien mesure le rapport entre le nombre de gènes communs et le nombre de gènes distincts des deux ensembles.",
    chord:"Les arcs relient des ensembles qui partagent des gènes. Leur épaisseur suit l’indice de Jaccard. Les numéros renvoient à la légende."
  };
  body.innerHTML=`<section class="functional">
    <div class="fnHead"><div><h2>Analyse fonctionnelle</h2><p>${esc(selected.spec.collection||"Collection locale")} · ${esc(record.stats.contrasts[index-1].label)}</p></div>
      <div class="fnExport" aria-label="Exporter la figure">
      ${["SVG","PNG","PDF"].map(f=>`<button data-format="${f.toLowerCase()}" disabled>${download} ${f}</button>`).join("")}</div></div>
    <div class="fnFilters">
      ${select("fnMode","Figure",modes,cfg.mode)}
      ${select("fnSource","Méthode",sources,cfg.source)}
      ${select("fnLimit","Afficher",{10:"Top 10",20:"Top 20",50:"Top 50"},cfg.limit)}
      ${input("fnThreshold","p ajustée ≤",cfg.threshold,'type="number" step="any" min="0" max="1"')}
      ${input("fnSearch","Rechercher une voie",cfg.search,'type="search" maxlength="200" placeholder="Nom, GO:…"')}
    </div>
    <div class="fnStatus"><span id="fnCount" role="status"></span>
      <details><summary>Filtres avancés et couleurs</summary>
      <div class="row">${input("fnSize","Taille minimale de la voie",cfg.min_size,'type="number" step="1" min="1" max="10000000"')}
      ${input("fnNes","|NES| minimal · GSEA",cfg.min_nes,'type="number" step="any" min="0"')}</div>
      <div class="row">${input("fnPositive","Positive / ORA",cfg.positive,'type="color"')}
      ${input("fnNegative","Négative",cfg.negative,'type="color"')}
      ${check("fnLegend","Légende",cfg.legend)}<button class="flat" id="fnPalette">Rétablir les couleurs</button></div></details>
    </div>
    <div id="fnMessage" role="alert"></div>
    <div id="fnFigure" class="scroll" role="region" aria-label="Figure fonctionnelle" tabindex="0" aria-busy="true"></div>
    <p id="fnHint"></p>
    <div id="fnDetail" hidden>
      <div class="fnHeading"><label for="fnTerm">Voie sélectionnée</label><select id="fnTerm"></select></div>
      <div id="fnTerms" class="row"></div>
      <div id="fnWarnings"></div>
      <div class="fnHead"><h3>Gènes de la voie <small id="fnMembers"></small></h3>
        <input id="fnFilter" aria-label="Rechercher dans les gènes" placeholder="Identifiant ou symbole…" type="search"></div>
      <div id="fnGenes"></div>
      <small>Cliquer sur un gène ouvre sa ligne dans l’onglet Gènes. Les p ajustées des gènes restent celles du modèle différentiel.</small>
    </div>
  </section>`;
  const panel=body.querySelector(".functional"),q=selector=>panel.querySelector(selector);
  const actions=[...panel.querySelectorAll("[data-format]")];
  const message=q("#fnMessage"),figure=q("#fnFigure"),term=q("#fnTerm"),counter=q("#fnCount");
  let activeRequest=false,revision=0,debounce,reply,currentView,exporting=false;
  function busy(value){
    figure.setAttribute("aria-busy",String(value));
    actions.forEach(button=>button.disabled=value||exporting||!reply?.svg)
  }
  function queue(ms=0){
    revision++;reply=null;busy(true);
    message.replaceChildren();q("#fnDetail").hidden=true;
    counter.textContent="Lecture des résultats…";
    clearTimeout(debounce);
    debounce=setTimeout(refresh,ms)
  }
  function change(){
    cfg.mode=q("#fnMode").value;
    cfg.source=cfg.mode==="dot"?"ora":["bars","curve"].includes(cfg.mode)?"gsea":q("#fnSource").value;
    q("#fnSource").value=cfg.source;
    q("#fnSource").disabled=["dot","bars","curve"].includes(cfg.mode)||Object.keys(sources).length===1;
    cfg.limit=Number(q("#fnLimit").value);
    cfg.threshold=Number(q("#fnThreshold").value);
    cfg.min_size=q("#fnSize").valueAsNumber;
    cfg.min_nes=Number(q("#fnNes").value);
    q("#fnNes").disabled=cfg.source!=="gsea";
    cfg.search=q("#fnSearch").value.trim();
    cfg.positive=q("#fnPositive").value;cfg.negative=q("#fnNegative").value;cfg.legend=q("#fnLegend").checked;
    q("#fnHint").textContent=hints[cfg.mode];
  }
  function genes(){
    const filter=fold(q("#fnFilter").value.trim()),gsea=reply.source==="gsea";
    const list=reply.genes.filter(g=>fold(g.id+" "+g.key).includes(filter));
    q("#fnMembers").textContent=num(list.length)+" / "+num(reply.genes.length);
    q("#fnGenes").innerHTML=table(["Identifiant","Clé GMT","log₂FC","p ajustée",gsea?"Noyau GSEA":"Retenu en ORA","Par groupe"],
      list.slice(0,200).map(g=>tr([`<button class="flat" data-fn-gene="${esc(g.id)}">${esc(g.id)}</button>`,esc(g.key),
        fmt(g.fc),fmt(g.p),(gsea?g.leading:g.p!=null&&g.p<run.options.alpha)?"Oui":"—",
        `<button data-expression="${esc(g.id)}">Expression</button>`])).join(""))+
      (list.length>200?"<small>Aperçu des 200 premiers gènes. Affinez la recherche.</small>":"")
  }
  function show(data){
    reply=data;
    counter.textContent=`${num(data.matched)} termes filtrés sur ${num(data.total)} · ${num(data.items.length)} dans la sélection`+
      (cfg.min_size>1?` · taille ≥ ${cfg.min_size}`:"")+(data.source==="gsea"&&cfg.min_nes?` · |NES| ≥ ${cfg.min_nes}`:"");
    figure.innerHTML=data.svg||note(data.matched?"Figure indisponible pour cette sélection.":"Aucun terme à ces seuils. Vérifiez la recherche, la p ajustée et les filtres avancés.");
    if(!data.items.length)return;
    cfg.term=data.term;
    term.innerHTML=data.items.map(row=>`<option value="${esc(row.term)}">${esc(row.term)}</option>`).join("");
    term.value=data.term;
    const r=data.items.find(row=>row.term===data.term);
    q("#fnTerms").innerHTML=`<b>${esc(r.term)}</b><span>p ajustée ${fmt(r.p)}</span><span>${num(r.size)} gènes</span>`+
      (data.source==="gsea"?`<span>NES ${fmt(r.score)}</span>`:`<span>${num(r.hits)} retenus</span>`);
    q("#fnWarnings").innerHTML=data.warnings.map(x=>note(x,"warn")).join("");
    q("#fnDetail").hidden=false;
    q("#fnFilter").value="";genes();
    for(const node of figure.querySelectorAll("[data-term]")){
      node.classList.toggle("fnSelected",node.dataset.term===data.term);
    }
  }
  async function refresh(){
    if(activeRequest||!panel.isConnected)return;
    const ticket=revision;
    activeRequest=true;change();
    try{
      if(!(cfg.threshold>0&&cfg.threshold<=1))throw Error("La p ajustée doit être supérieure à 0 et au plus égale à 1.");
      if(!q("#fnSize").checkValidity()||!Number.isInteger(cfg.min_size)||!q("#fnNes").checkValidity()||cfg.min_nes<0)
        throw Error("Taille entière ≥ 1 et |NES| ≥ 0 requis.");
      const view={...cfg},data=await studio.task("functional",{id:run.id,view});
      if(!panel.isConnected||ticket!==revision)return;
      show(data);currentView={...cfg};
      resultState.functions??={};resultState.functions[index]=currentView;rememberResults()
    }catch(error){
      if(ticket===revision){
        reply=null;figure.replaceChildren();counter.textContent="Affichage interrompu";
        message.innerHTML=note(error.message,"warn")
      }
    }finally{
      activeRequest=false;
      if(ticket===revision)busy(false);
      else{clearTimeout(debounce);debounce=setTimeout(refresh,50)}
    }
  }
  for(const id of ["fnMode","fnSource","fnLimit","fnPositive","fnNegative","fnLegend"])
    q("#"+id).onchange=()=>queue();
  for(const id of ["fnSearch","fnThreshold","fnSize","fnNes"])q("#"+id).oninput=()=>queue(260);
  q("#fnPalette").onclick=()=>{
    q("#fnPositive").value=palette.positive;
    q("#fnNegative").value=palette.negative;
    queue()
  };
  term.onchange=()=>{cfg.term=term.value;queue()};
  figure.onclick=e=>{
    const row=e.target.closest("[data-term]");
    if(row&&reply){cfg.term=row.dataset.term;queue()}
  };
  q("#fnFilter").oninput=()=>{if(reply)genes()};
  q("#fnGenes").onclick=e=>{
    const expression=e.target.closest("[data-expression]");
    if(expression){
      $('.tabs [data-tab="studio"]').click();
      $("#geneKey").value=expression.dataset.expression;$("#showExpression").click();return
    }
    const b=e.target.closest("[data-fn-gene]");
    if(!b)return;
    const gene=b.dataset.fnGene;
    $('.tabs [data-tab="genes"]').click();$("#search").value=gene;$("#search").oninput()
  };
  for(const b of actions)b.onclick=async()=>{
    const format=b.dataset.format.toLowerCase(),svg=reply?.svg,view=currentView;
    if(!svg||exporting)return;
    const ticket=revision;
    exporting=true;busy(false);message.textContent="Préparation du "+b.dataset.format+"…";
    try{
      if(format==="svg")await studio.downloadText("oakley-plot.svg",svg);
      else{
        const data=format==="png"?await pngFigure(svg):(await studio.task("functional",{id:run.id,view,pdf:true})).content;
        if(!panel.isConnected||ticket!==revision)return;
        if(bridge){
          const path=await bridge.postMessage({action:"figure",format,content:data});
          if(path)toast("Figure enregistrée dans "+path)
        }else{
          const a=document.createElement("a");
          const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));
          a.download="oakley-figure."+format;
          a.href=URL.createObjectURL(new Blob([bytes],{type:format==="png"?"image/png":"application/pdf"}));
          a.click();setTimeout(()=>URL.revokeObjectURL(a.href),30000)
        }
      }
      if(ticket===revision)message.replaceChildren()
    }catch(err){if(ticket===revision)message.innerHTML=note(err.message||err,"warn")}
    finally{exporting=false;busy(!reply)}
  };
  queue()
}

async function pngFigure(svg){
  const url=URL.createObjectURL(new Blob([svg],{type:"image/svg+xml;charset=utf-8"}));
  try{
    const img=new Image();
    img.src=url;await img.decode();
    const scale=Math.min(3,Math.sqrt(12000000/(img.naturalWidth*img.naturalHeight)));
    const canvas=document.createElement("canvas");
    canvas.width=Math.round(img.naturalWidth*scale);canvas.height=Math.round(img.naturalHeight*scale);
    canvas.getContext("2d").drawImage(img,0,0,canvas.width,canvas.height);
    const data=canvas.toDataURL("image/png").split(",")[1];
    if(!data)throw Error("Échec du rendu PNG. Réduisez le nombre de termes.");
    return data
  }finally{URL.revokeObjectURL(url)}
}
