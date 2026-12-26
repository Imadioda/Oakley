"use strict";

// WebKit uses an ephemeral profile. SQLite is the single durable store.
const drafts=(()=>{
  const values=new Map(),versions=new Map(),pending=new Map(),errors=new Map();
  let delay,writing,activeKey;
  const dialog=$("#draftDialog"),button=$("#draftsButton");
  const uid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");
  const get=key=>values.get(key)?.value;
  const items=()=>[...values.entries()].filter(([key])=>/^(form|pipeline):/.test(key))
    .sort((a,b)=>b[1].updated-a[1].updated);
  function paint(){
    const count=items().length;
    button.hidden=!count&&!errors.size;
    button.innerHTML=sym("document")+`Brouillons <span class="count">${count}</span>`;
    const hint=$("#resumeDraft");
    if(hint){
      hint.hidden=!count||view!=="home";
      hint.textContent=count===1?"Reprendre un brouillon":`Reprendre un brouillon (${count})`
    }
    const status=$("#formState")||$("#editorState");
    if(!status||!activeKey)return;
    const failure=errors.get(activeKey);
    if(failure||pending.has(activeKey)||get(activeKey)){
      status.textContent=failure?"Échec de sauvegarde":pending.has(activeKey)?"Sauvegarde…":"Brouillon enregistré";
      status.title=failure||"Ouvrir Brouillons pour reprendre ou supprimer.";
      status.classList.toggle("unsaved",!!failure)
    }else if(status.textContent==="Sauvegarde…"||status.classList.contains("unsaved")){
      status.textContent=status.id==="editorState"?"Exécution locale · Nextflow":"";
      status.title="";status.classList.remove("unsaved")
    }
  }
  async function load(){
    const rows=await api("/api/workspace");
    values.clear();versions.clear();
    for(const [key,row] of Object.entries(rows)){
      values.set(key,row);
      versions.set(key,row.version)
    }
    paint()
  }
  function put(key,value){
    const json=JSON.stringify(value);
    if(json===JSON.stringify(get(key)??null))return;
    if(value===null)values.delete(key);
    else values.set(key,{updated:Date.now()/1000,value:JSON.parse(json)});
    pending.set(key,{key,value:JSON.parse(json),version:uid()});
    errors.delete(key);
    clearTimeout(delay);delay=setTimeout(background,500);
    paint()
  }
  async function drain(){
    // Only one write per key can be in flight, even when navigation and Quit overlap.
    const attempted=new Set();
    while(true){
      const change=[...pending.values()].find(c=>!attempted.has(c.version));
      if(!change)break;
      attempted.add(change.version);
      const {key,version,value}=change;
      try{
        await api("/api/workspace",{...change,base:versions.get(key)||null});
        if(value===null)versions.delete(key);
        else versions.set(key,version);
        if(pending.get(key)===change)pending.delete(key);
        errors.delete(key)
      }catch(e){errors.set(key,e.message)}
      paint()
    }
    if(errors.size)throw Error([...errors.values()][0])
  }
  async function flush(){
    clearTimeout(delay);
    if(!writing)writing=drain().finally(()=>{writing=null});
    await writing;
    if(pending.size)await flush()
  }
  function background(){
    flush().catch(e=>toast("Sauvegarde incomplète. "+e.message))
  }
  function leave(){
    activeKey=null;
    if(pending.size)background()
  }
  function watch(key){activeKey=key;paint()}
  function title(key,value){
    if(key.startsWith("pipeline:"))return byId(key.slice(9))?.spec.name||"Pipeline";
    return value.spec.name||"Expérience sans nom"
  }
  function show(){
    const rows=items();
    dialog.innerHTML=`<div class="row spread"><h2 id="draftTitle">Brouillons</h2>
      <button class="flat" id="closeDrafts" aria-label="Fermer">${sym("close")}</button></div>
      <p>Enregistrés sur ce Mac. Supprimer un brouillon conserve vos fichiers, vos expériences et leurs résultats.</p>
      ${errors.size?note([...errors.values()][0],"warn")+'<button id="retryDraft">Réessayer</button>':""}
      ${rows.map(([key,{value,updated}])=>{
        const type=key.startsWith("pipeline:")?"Pipeline · "+revisionLabel(byId(key.slice(9))||{}):value.parent?"Nouvelle version":"Nouvelle expérience";
        return `<section class="draftItem" data-key="${esc(key)}"><div><strong>${esc(title(key,value))}</strong>
          <small>${type} · ${date(updated)}</small></div>
          <div class="row"><button class="resume">Reprendre</button><button class="danger discard">Supprimer</button></div></section>`
      }).join("")||"<p>Aucun brouillon.</p>"}`;
    if(!dialog.open)dialog.showModal()
  }
  dialog.onclick=async e=>{
    const action=e.target.closest("button");if(!action)return;
    if(action.id==="closeDrafts"){dialog.close();return}
    if(action.id==="retryDraft"){try{await flush()}catch{}show();return}
    const row=action.closest(".draftItem"),key=row.dataset.key,draft=get(key);
    if(action.matches(".discard")){
      action.closest(".row").innerHTML='<button class="cancelDiscard">Annuler</button><button class="danger confirmDiscard">Confirmer la suppression</button>';
      return
    }
    if(action.matches(".cancelDiscard")){show();return}
    if(action.matches(".confirmDiscard")){
      const current=key===activeKey;
      put(key,null);
      try{await flush()}catch(e){
        if(pending.has(key)){pending.delete(key);values.set(key,{value:draft,updated:Date.now()/1000});errors.delete(key);paint();show();toast(e.message);return}
      }
      dialog.close();
      if(current){
        if(key.startsWith("pipeline:"))study(key.slice(9),"pipeline");
        else await library()
      }
      toast("Brouillon supprimé.");return
    }
    if(action.matches(".resume")){
      dialog.close();origin="home";filter="";
      if(key.startsWith("pipeline:"))study(key.slice(9),"pipeline");
      else newStudy(draft.spec,!!draft.parent,{key,...draft})
    }
  };
  button.onclick=show;
  $("#resumeDraft").onclick=show;
  return {load,get,put,uid,watch,leave,paint,show,flush,background}
})();

window.flushOakley=()=>drafts.flush();
window.addEventListener("pagehide",drafts.background);
document.addEventListener("visibilitychange",()=>{if(document.hidden)drafts.background()});
