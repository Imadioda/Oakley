"use strict";

// All statistical summaries originate in the local comparison task. Display
// filters below only select and order existing rows for the chart and table.
function comparisonTable(box,data,{safely,downloadText,documentHTML}){
  const {runs,pairs,rows,patterns,pathways}=data;
  const ink="#19243e",muted="#53627b",accent="#4b4ac9",green="#087c72",red="#b74452",line="#dce3ed";
  const series=runs.map((_,i)=>"S"+(i+1)),title=data.case+" vs "+data.control;
  const label=m=>series.filter((_,i)=>m[i]==="1").join(" + ");
  const masks=Object.entries(patterns).sort(([a,x],[b,y])=>y-x||a.localeCompare(b));
  const pairName=p=>series[p.i]+" × "+series[p.j];
  const short=(s,n)=>s.length>n?s.slice(0,n-1)+"…":s;
  const signed=x=>(x>0?"+":"")+x.toLocaleString("fr-FR",{maximumSignificantDigits:3});
  const rho=x=>x==null?"—":x>0.9995&&x<1?"> 0,999":x<-.9995&&x> -1?"< −0,999":x.toFixed(3).replace(".",",");
  const pct=x=>x==null?"—":(100*x).toFixed(1).replace(".",",")+" %";
  const threshold=`p ajustée < ${data.alpha}   ·   |log₂FC| ≥ ${data.effect}`;
  const text=(x,y,t,anchor="start",size=13,color=ink,weight=400)=>
    `<text x="${x}" y="${y}" text-anchor="${anchor}" fill="${color}" font-size="${size}" font-weight="${weight}">${esc(t)}</text>`;
  const rect=(x,y,w,h,fill,r=4)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}"/>`;
  const rule=(x,y,u,v,col=line,width=1)=>`<path d="M${x} ${y}L${u} ${v}" stroke="${col}" stroke-width="${width}"/>`;
  const dot=(x,y,r,col)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${col}"/>`;
  function figure(heading,body,bottom,caption){
    const h=bottom+50+runs.length*19;
    const desc=short(title,32)+"   ·   "+threshold;
    return `<svg xmlns="http://www.w3.org/2000/svg" width="840" height="${h}" viewBox="0 0 840 ${h}"
      font-family="Helvetica,Arial,sans-serif" role="img" aria-label="${esc(heading)}">`+
      rect(0,0,840,h,"white")+text(22,31,heading,"start",19,ink,700)+text(22,54,desc,"start",13,muted)+
      body+text(22,bottom+12,caption,"start",12,muted)+rule(22,bottom+24,818,bottom+24)+
      runs.map((r,i)=>text(22,bottom+44+19*i,series[i],"start",12,accent,700)+
        text(56,bottom+44+19*i,short(r.name,52)+"   ·   "+r.method+"   ·   "+r.id.slice(0,8),"start",12,muted)).join("")+"</svg>"
  }
  function upset(mask){
    const start=50+runs.length*49;
    let body=series.map((s,i)=>text(48+i*49,88,s,"middle",13,muted,600)).join("")+
      text(start,88,"Gènes retenus","start",13,muted,600)+text(814,88,"Part de l’union","end",13,muted,600);
    masks.forEach(([m,n],k)=>{
      const y=118+39*k,selected=mask===m;
      const desc=label(m)+" uniquement · "+num(n)+" gènes";
      body+=`<g data-mask="${m}" role="button" tabindex="0" aria-label="${desc}" aria-pressed="${selected}"><title>${desc}</title>`+
        rect(15,y-18,810,36,selected?"#ececff":k%2?"#f6f8fc":"white")+
        rule(48+49*m.indexOf("1"),y,48+49*m.lastIndexOf("1"),y,accent,3)+
        series.map((_,i)=>dot(48+49*i,y,m[i]==="1"?8:5,m[i]==="1"?accent:line)).join("")+
        rect(start,y-9,Math.max(1,(650-start)*n/masks[0][1]),18,mask&&!selected?"#a8a9e3":accent)+
        text(717,y+5,num(n),"end",15,ink,700)+text(814,y+5,pct(n/rows.length),"end",13,muted)+"</g>"
    });
    return figure("Intersections exclusives · UpSet",body,119+39*masks.length,
      "Chaque ligne regroupe les gènes retenus exactement dans les séries marquées. Union de "+num(rows.length)+" gènes.")
  }

  function similarity(){
    let body=text(22,92,"Séries","start",13,muted,600)+text(145,92,"Spearman · log₂FC","start",14,ink,600)+
      text(535,92,"Jaccard · gènes retenus","start",14,ink,600);
    for(const [x,t] of [[145,"−1"],[275,"0"],[405,"+1"],[535,"0"],[637,"50 %"],[739,"100 %"]])
      body+=text(x,115,t,"middle",12,muted);
    pairs.forEach((p,k)=>{
      const y=143+k*43;
      const desc=pairName(p)+" · ρ "+rho(p.rho)+" · "+num(p.shared)+" en commun sur "+num(p.union);
      body+=`<g data-pair="${k}" tabindex="0" role="button" aria-label="${esc(desc)}"><title>${esc(desc)}</title>`+
        rect(14,y-20,812,40,k%2?"#f6f8fc":"white")+text(22,y+5,pairName(p),"start",14,ink,600)+
        rule(145,y,405,y,line,4)+rule(275,y-10,275,y+10,muted)+rule(535,y,739,y,line,4);
      if(p.rho!=null){
        const x=275+130*p.rho,color=p.rho<0?red:green;
        body+=rule(275,y,x,y,color,5)+dot(x,y,7,color)
      }
      if(p.jaccard!=null)body+=rule(535,y,535+204*p.jaccard,y,accent,5)+dot(535+204*p.jaccard,y,7,accent);
      body+=text(495,y+5,rho(p.rho),"end",14,ink,600)+text(813,y+5,pct(p.jaccard),"end",14,ink,600)+"</g>"
    });
    return figure("Similarité par paire",body,146+43*pairs.length,
      "ρ sur les "+num(data.tested)+" gènes comparables. Jaccard = intersection / union des gènes retenus dans la paire. Tiret si indéfini.")
  }

  function scatter(p){
    const {i,j}=p,mid=224,center=273,radius=166;
    const union=rows.filter(r=>r.mask[i]==="1"||r.mask[j]==="1");
    if(!union.length)return "";
    let extent=0;
    for(const r of union)extent=Math.max(extent,Math.abs(r.values[i][0]),Math.abs(r.values[j][0]));
    const limit=extent||1;
    let body="";
    for(let n=-2;n<=2;n++){
      const delta=n*radius/2;
      body+=rule(mid+delta,center-radius,mid+delta,center+radius,n?line:muted)+
        rule(mid-radius,center+delta,mid+radius,center+delta,n?line:muted)+
        text(mid+delta,461,signed(limit*n/2),"middle",12,muted)+text(48,center-delta+4,signed(limit*n/2),"end",12,muted)
    }
    body+=rule(mid-radius,center+radius,mid+radius,center-radius,"#8994ab",1.5)+
      text(58,85,series[j]+" · log₂FC","start",14,ink,600)+text(mid,486,series[i]+" · log₂FC","middle",14,ink,600);
    const points=[[],[],[],[]],colors=[accent,muted,green,red];
    // Cap the vector layer only. All counts and metrics use the full pair.
    const count=Math.min(1800,union.length);
    for(let k=0;k<count;k++){
      const r=union[Math.floor(k*union.length/count)],x=r.values[i][0],y=r.values[j][0];
      const category=r.mask[i]!==r.mask[j]?0:!x||!y?1:(x>0)===(y>0)?2:3;
      const desc=r.gene+" · "+series[i]+" "+signed(x)+" · "+series[j]+" "+signed(y);
      points[category].push(`<g data-gene="${esc(r.gene)}"><title>${esc(desc)}</title>`+
        dot((mid+radius*x/limit).toFixed(2),(center-radius*y/limit).toFixed(2),count>500?2.7:4,colors[category])+"</g>")
    }
    body+='<g opacity=".82">'+points.flat().join("")+"</g>"+text(448,133,pairName(p),"start",18,ink,700)+
      text(448,160,"ρ "+rho(p.rho)+"   ·   Jaccard "+pct(p.jaccard),"start",15,muted);
    const groups=[["Une seule série",p.union-p.shared],["Deux séries, effet nul dans l’une",p.shared-p.same-p.opposite],
      ["Deux séries, même sens",p.same],["Deux séries, sens opposés",p.opposite]];
    groups.forEach(([name,n],k)=>{
      body+=dot(454,210+k*36,6,colors[k])+text(472,215+k*36,name,"start",14)+text(807,215+k*36,num(n),"end",15,ink,600)
    });
    body+=text(448,385,"La diagonale indique des effets égaux.","start",13,muted)+
      text(448,408,"Chaque point représente un gène.","start",13,muted);
    return figure("Concordance des effets · "+pairName(p),body,502,
      num(count)+" points sur "+num(p.union)+" gènes retenus dans au moins une des deux séries. "+
      (count<union.length?"Sous-échantillonnage régulier par identifiant.":"Les deux axes ont la même échelle."))
  }


  const profiles={
    all:"Tous les gènes retenus",same:"Même sens dans toutes les séries",opposite:"Sens opposés",single:"Une seule série",
    shared:"Retenus dans toutes les séries"
  };
  const full="1".repeat(runs.length);
  const match={
    all:()=>true,shared:r=>r.mask===full,opposite:r=>r.opposite,
    single:r=>r.mask.indexOf("1")===r.mask.lastIndexOf("1"),
    same:r=>r.mask===full&&!r.opposite&&r.values.every(([x])=>x!==0)
  };
  const signedSets=pathways.find(p=>p.source==="gsea"&&p.rows.length);
  function heat(items,heading,sets=false){
    if(!items.length)return "";
    const top=items.slice(0,20),left=sets?372:202,width=(816-left)/series.length;
    const max=Math.max(...top.flatMap(r=>r.values.map(([v])=>Math.abs(v))))||1;
    let body=series.map((s,i)=>text(left+(i+.5)*width,85,s,"middle",14,muted,600)).join("");
    for(const [k,r] of top.entries()){
      const y=96+k*25,name=sets?r.term:r.gene;
      body+=(sets?"<g>":`<g data-gene="${esc(name)}">`)+`<title>${esc(name)}</title>`+
        text(left-14,y+16,short(name,sets?48:23),"end",13);
      r.values.forEach(([v,p],i)=>{
        const x=left+i*width,t=Math.abs(v)/max;
        const picked=sets?p<data.alpha:r.mask[i]==="1";
        const rgb=v>=0?[183,68,82]:[40,85,170];
        const channels=rgb.map(c=>Math.round(250+(c-250)*t));
        const shade="rgb("+channels.join(",")+")";
        // Choose the higher contrast for small numeric labels on the heatmap.
        const luminance=channels.reduce((sum,c,j)=>sum+[.2126,.7152,.0722][j]*((c/255+.055)/1.055)**2.4,0);
        body+=`<g><title>${esc(name)} · ${series[i]} · ${signed(v)} · p ajustée ${fmt(p)}</title>`+
          rect(x,y,width-3,23,shade,2)+text(x+width/2,y+16,signed(v)+(picked?" *":""),"middle",13,luminance<.179?"white":"black",picked?700:400)+"</g>"
      });
      body+="</g>"
    }
    const y=110+top.length*25;
    body+=dot(28,y,5,"#2855aa")+text(41,y+4,"Négatif")+dot(129,y,5,red)+text(142,y+4,"Positif")+
      text(225,y+4,sets?"* p ajustée sous le seuil":"* gène retenu dans la série")+
      text(815,y+4,"Échelle commune ±"+signed(max).slice(1),"end",12,muted);
    return figure(heading,body,y+17,sets?
      "NES de fgsea. Jusqu’à 20 voies, classées par récurrence puis par meilleure p ajustée. Le seuil de log₂FC ne filtre pas les voies.":
      num(top.length)+" sur "+num(items.length)+(items.length===1?" gène":" gènes")+" de la sélection. Valeurs log₂FC du modèle, sans réduction par ligne.")
  }

  const metadata=table(["Série","Expérience","Méthode","Lot","Covariables","Testés"],runs.map((r,i)=>
    tr([series[i],esc(r.name)+`<small>${esc(r.id)} · contraste ${r.contrast}</small>`,esc(r.method),r.batch?"Oui":"Non",esc(r.factors.join(", ")),num(r.tested)])).join(""));
  const pathTables=pathways.map(d=>{
    const gsea=d.source==="gsea";
    const head=["Voie",...series.map(x=>x+(gsea?" · NES":" · Gènes retenus")+" / p ajustée")];
    return `<h3>${gsea?"GSEA":"Surreprésentation"} · comparaison des voies</h3>
      <p>${num(d.tested)} termes testés en commun · ${num(d.selected)} sous le seuil dans au moins une série · ${num(d.shared)} dans toutes.
      Seule la p ajustée filtre les voies. Chaque série conserve son univers de gènes et ses seuils d’origine.${d.selected>50?" Les 50 premières voies sont présentées.":""}</p>`+
      (d.rows.length?table(head,d.rows.map(r=>tr([esc(r.term),...r.values.map(([v,p])=>(gsea?fmt(v):num(v))+" / "+fmt(p))])).join("")):"")
  }).join("");
  const summary=`<h3>${esc(title)} · ${esc(data.organism)}</h3>
    <p>${num(data.tested)} gènes comparables · ${num(data.shared)} retenus dans toutes les séries · ${num(data.opposite)} avec effets de signes opposés parmi les séries qui les retiennent.</p>`;
  const cautions=data.warnings.map(x=>note(x,"warn")).join("")+
    "<p>Comparaison descriptive. Une différence de significativité ne démontre pas une différence d’effet.</p>";
  const headers=["Gène","Séries retenues",...series.map(x=>x+" · log₂FC / p ajustée")];
  const geneRows=items=>table(headers,items.map(r=>tr([esc(r.gene),label(r.mask)+(r.opposite?" ⇅":""),...r.values.map(([v,p])=>fmt(v)+" / "+fmt(p))])).join(""));
  const views={upset:"Intersections",similarity:"Similarité",scatter:"Effets par paire",heat:"Profils des gènes"};
  if(signedSets)views.sets="Voies GSEA";
  const hints={
    upset:"Cliquez sur une ligne pour isoler son intersection dans le tableau. Cliquez à nouveau pour rétablir tous les gènes.",
    similarity:"Cliquez sur une paire pour examiner ses effets. Spearman compare les rangs des log₂FC sur les gènes comparables. Il faut au moins trois gènes et des effets variables dans chaque série. Jaccard est indéfini si les deux listes sont vides.",
    scatter:"Survolez un point pour lire ses effets. Cliquez dessus pour retrouver le gène dans le tableau. Les couleurs décrivent uniquement la paire choisie.",
    heat:"Filtrez les profils puis choisissez le classement. Les effets opposés concernent au moins deux séries qui retiennent ce gène. Cliquez sur une ligne pour afficher ses valeurs.",
    sets:"Les couleurs indiquent le sens du classement dans chaque série. Une différence de signe ne suffit pas à démontrer une activation ou une inhibition."
  };
  box.innerHTML=summary+`<div class="cmpToolbar">
    <div class="cmpViews" role="group" aria-label="Figure de comparaison">${Object.entries(views).map(([v,t])=>`<button data-cmp="${v}">${t}</button>`).join("")}</div>
    <div class="cmpExports"><button id="cmpSvg">${download} SVG</button><button id="cmpPng">${download} PNG</button></div></div>
    <div id="cmpPair" class="cmpFields">${select("pairId","Paire affichée",Object.fromEntries(pairs.map((p,i)=>[i,pairName(p)])),0)}</div>
    <div id="cmpControls" class="cmpFields">
      ${select("cmpProfile","Profil",profiles,"all")}
      ${select("cmpOrder","Classer par",{spread:"Écart de log₂FC",strength:"Effet absolu minimal",name:"Identifiant"},"spread")}
    </div>
    <div class="scroll" id="cmpPlot"></div><p id="cmpHint"></p>
    <div class="row geneTools"><input id="filterGene" type="search" aria-label="Filtrer les gènes" placeholder="Rechercher un gène">
    <button id="cmpReset">Tout afficher</button><button id="exportComparison">${download} Rapport HTML</button></div>
    <div id="comparisonRows"></div>
    <details class="cmpMeta"><summary>Paramètres des séries et précautions</summary>${metadata}</details>
    ${cautions}
    ${pathTables?`<details class="cmpMeta"><summary>Tableaux des voies comparables</summary>${pathTables}</details>`:""}`;
  const get=id=>box.querySelector("#"+id);
  let mode=rows.length?"upset":"similarity",mask="",exact="",svg="";
  const chart=get("cmpPlot");
  const pair=()=>pairs[+get("pairId").value];
  const scores={spread:r=>Math.max(...r.values.map(v=>v[0]))-Math.min(...r.values.map(v=>v[0])),
    strength:r=>Math.min(...r.values.map(v=>Math.abs(v[0])))};
  function orderByEffect(items,score){
    const ranked=items.map(r=>({r,s:score(r)}));
    ranked.sort((a,b)=>b.s-a.s);
    return ranked.map(x=>x.r)
  }
  function filteredRows(){
    const profile=get("cmpProfile").value,search=fold(get("filterGene").value.trim()),p=pair();
    const filtered=rows.filter(r=>{
      if(exact?r.gene!==exact:!fold(r.gene).includes(search))return false;
      if(mode==="scatter")return r.mask[p.i]==="1"||r.mask[p.j]==="1";
      if(mode==="heat")return match[profile](r);
      return mode!=="upset"||!mask||r.mask===mask
    });
    const score=scores[get("cmpOrder").value];
    return mode==="heat"&&score?orderByEffect(filtered,score):filtered
  }
  function draw(){
    const filtered=filteredRows(),profile=get("cmpProfile").value;
    for(const b of box.querySelectorAll("[data-cmp]"))b.setAttribute("aria-pressed",String(mode===b.dataset.cmp));
    get("cmpControls").hidden=mode!=="heat";get("cmpPair").hidden=mode!=="scatter"||pairs.length===1;
    svg=mode==="upset"?(rows.length?upset(mask):""):mode==="similarity"?similarity():mode==="scatter"?scatter(pair()):
      mode==="sets"?heat(signedSets.rows,"Voies GSEA · NES",true):heat(filtered,"Profils · "+profiles[profile]);
    chart.innerHTML=svg||note("Aucun résultat pour cette sélection. Vérifiez le profil et les seuils.");
    if(chart.querySelector("[data-gene],[data-mask],[data-pair]"))chart.querySelector("svg").setAttribute("role","group");
    const points=chart.querySelectorAll("[data-gene]");
    points.forEach((point,i)=>{
      point.setAttribute("role","button");
      point.setAttribute("tabindex",String(exact?point.dataset.gene===exact?0:-1:i===0?0:-1));
      point.setAttribute("aria-label",Array.from(point.querySelectorAll("title"),t=>t.textContent).join(" · "))
    });
    get("cmpSvg").disabled=get("cmpPng").disabled=!svg;
    get("cmpHint").textContent=hints[mode]+(points.length?" Au clavier, utilisez les flèches puis Entrée.":"");
    const scope=mode==="upset"&&mask?label(mask)+" uniquement":mode==="scatter"?pairName(pair()):mode==="heat"?profiles[profile]:"Toutes les séries";
    get("comparisonRows").innerHTML=`<small role="status">${esc(scope)} · ${num(filtered.length)} ${filtered.length===1?"gène":"gènes"}${filtered.length>100?" · aperçu des 100 premiers":""}</small>`+
      (filtered.length?geneRows(filtered.slice(0,100)):note(rows.length?"Aucun gène dans ce filtre.":"Aucun gène retenu aux seuils choisis."))
    const scroll=get("comparisonRows").querySelector(".scroll");
    if(scroll){
      scroll.tabIndex=0;scroll.setAttribute("role","region");
      scroll.setAttribute("aria-label","Gènes de la sélection")
    }
  }
  function reset(){
    mask="";exact="";get("filterGene").value="";get("cmpProfile").value="all";get("cmpOrder").value="spread"
  }
  function switchView(v){
    mode=v;reset();draw()
  }
  box.querySelectorAll("[data-cmp]").forEach(b=>b.onclick=()=>switchView(b.dataset.cmp));
  chart.onclick=e=>{
    const node=e.target.closest("[data-mask],[data-pair],[data-gene]");
    if(!node)return;
    const d=node.dataset;
    if(d.mask){mask=mask===d.mask?"":d.mask;exact="";get("filterGene").value="";draw()}
    if(d.pair!=null){get("pairId").value=d.pair;switchView("scatter")}
    if(d.gene){exact=d.gene;get("filterGene").value=exact;draw()}
    if(d.pair==null)get("comparisonRows").querySelector("small").scrollIntoView({block:"nearest"})
  };
  chart.onkeydown=e=>{
    const point=e.target.closest("[data-gene]");
    if(point&&["ArrowRight","ArrowDown","ArrowLeft","ArrowUp","Home","End"].includes(e.key)){
      e.preventDefault();
      const points=Array.from(chart.querySelectorAll("[data-gene]"));
      const step=["ArrowRight","ArrowDown"].includes(e.key)?1:-1;
      const i=e.key==="Home"?0:e.key==="End"?points.length-1:points.indexOf(point)+step;
      if(points[i]){
        point.setAttribute("tabindex","-1");points[i].setAttribute("tabindex","0");points[i].focus()
      }
      return
    }
    if((e.key==="Enter"||e.key===" ")&&e.target.matches("[role=button]")){
      e.preventDefault();
      const m=e.target.dataset.mask;
      e.target.dispatchEvent(new MouseEvent("click",{bubbles:true}));
      if(point){
        chart.querySelector('[data-gene][tabindex="0"]')?.focus({preventScroll:true});
        return
      }
      (m?chart.querySelector(`[data-mask="${m}"]`):box.querySelector('[data-cmp="scatter"]'))?.focus({preventScroll:true})
    }
  };
  get("filterGene").oninput=()=>{exact="";draw()};
  get("cmpReset").onclick=()=>{reset();draw()};
  get("pairId").onchange=()=>switchView("scatter");
  get("cmpProfile").onchange=()=>{exact="";get("filterGene").value="";draw()};
  get("cmpOrder").onchange=draw;
  get("cmpSvg").onclick=safely(()=>downloadText("oakley-plot.svg",svg));
  get("cmpPng").onclick=safely(async()=>{
    const content=await pngFigure(svg);
    if(bridge){
      const path=await bridge.postMessage({action:"figure",format:"png",content});
      if(path)toast("Figure enregistrée dans "+path)
    }else{
      const a=document.createElement("a");
      a.download="oakley-comparison.png";a.href="data:image/png;base64,"+content;a.click()
    }
  });
  get("exportComparison").onclick=safely(()=>{
    const filtered=filteredRows(),search=get("filterGene").value.trim();
    const scope=mode==="heat"?profiles[get("cmpProfile").value]+" · "+get("cmpOrder").selectedOptions[0].textContent:
      mode==="upset"&&mask?label(mask)+" uniquement":mode==="scatter"?pairName(pair()):views[mode];
    const profile=mode==="heat"?svg:heat(orderByEffect(filtered,scores.spread),"Profils · plus grands écarts de log₂FC");
    const selection="<h2>Sélection affichée</h2><p>"+esc(scope)+
      (search?(exact?" · identifiant exact « ":" · recherche « ")+esc(search)+" »":"")+
      " · "+num(filtered.length)+(filtered.length===1?" gène":" gènes")+"</p>"+
      (profile||"<p>Aucun gène dans ce filtre. Aucun profil à afficher.</p>");
    const figures=[rows.length?upset(mask):"",similarity(),scatter(pair())];
    if(signedSets)figures.push(heat(signedSets.rows,"Voies GSEA · NES",true));
    const metrics=table(["Paire","Spearman","Jaccard","Union","Communs","Même sens","Sens opposés"],
      pairs.map(p=>tr([pairName(p),esc(rho(p.rho)),pct(p.jaccard),...([p.union,p.shared,p.same,p.opposite].map(num))])).join(""));
    return downloadText("oakley-comparison.html",documentHTML("Comparaison · "+title,
      summary+"<p>"+esc(threshold)+"</p>"+metadata+cautions+selection+"<h2>Vue globale · avant filtrage visuel</h2>"+figures.join("")+metrics+
      table(["Intersection exclusive","Gènes"],masks.map(([m,n])=>tr([label(m),num(n)])).join(""))+
      pathTables+"<h2>Gènes retenus avant filtrage visuel</h2>"+geneRows(rows)))
  });
  draw()
}
