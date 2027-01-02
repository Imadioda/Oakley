const {chromium}=require("playwright"),fs=require("fs"),{spawn}=require("child_process"),assert=require("node:assert/strict"),{once}=require("events")
// Optional Playwright regression test. Run from the repository root.
const path=require("node:path")
const scratch=fs.mkdtempSync(path.join(require("node:os").tmpdir(),"oakley-ui-"))
const env={...process.env,OAKLEY_HOME:path.join(scratch,"preview-test-library"),PYTHONPATH:process.cwd()}
const token=require("crypto").randomBytes(32).toString('hex'), t=scratch
async function main(){
 require("child_process").execFileSync(".venv/bin/python",["tests/preview_fixture.py"],{env})
 const srv=spawn(".venv/bin/python",["-u","-m","oakley.server"],{stdio:["ignore","pipe","inherit"],env:{...env,OAKLEY_TOKEN:token}})
 let browser,p
 try{
 const port=Number(String((await once(srv.stdout,"data"))[0]).trim()),base="http://127.0.0.1:"+port
 browser=await chromium.launch({executablePath:process.env.CHROME,args:["--disable-background-networking","--disable-sync","--disable-component-update"]})
 const ctx=await browser.newContext({viewport:{width:1366,height:768},acceptDownloads:true})
 await ctx.route("**/*",route=>route.request().url().startsWith(base+"/")?route.continue():route.abort())
 p=await ctx.newPage();p.setDefaultTimeout(30000)
 const errs=[]
 p.on("pageerror",err=>{console.log(err.message);errs.push(err.message)})
 p.on("response",async r=>{if(r.status()>=400){console.log('HTTP',r.status(),await r.text());errs.push([r.status(),r.url().split('?')[0]])}})
 const click=s=>p.click(s),text=s=>p.innerText(s),shot=s=>p.screenshot({path:t+"/"+s+".png"})
 async function axe(){
  await p.evaluate(require("axe-core").source)
  assert.deepEqual(await p.evaluate(async()=> (await axe.run(document,{runOnly:['region','color-contrast','label','button-name','select-name']})).violations.map(v=>[v.id,v.nodes.map(n=>n.target.join(" ")).join(",").slice(0,200)])),[])
 }
 async function wait(q,s){await p.waitForFunction(([q,s])=>document.querySelector(q)?.innerText.includes(s),[q,s])}
 async function open(i){await click("#nav [data-nav=history]");await click('tr[data-job="'+String(i).repeat(32)+'"]');await click('.tabs [data-tab=summary]');await p.waitForSelector('.contrastBar')}
 async function download(s){
  const [d]=await Promise.all([p.waitForEvent("download"),click(s)])
  return fs.readFileSync(await d.path(),"utf8").trim()
 }
 await p.goto(base+"/#"+token);await p.waitForSelector("#nav button");await axe()
 await p.reload();await p.waitForSelector("#nav button");assert.equal(p.url(),base+"/")
 const guest=await ctx.newPage();await guest.goto(base+"/");await guest.waitForSelector("#page .warn",{timeout:18000});assert.match(await guest.innerText("#page"),/Session expirée/);await guest.close()
 console.log("session OK")
 await click("#new");await p.waitForSelector("#inputs .pathHelp");assert.equal(await p.locator("#inputs [data-pick]").count(),0)
 await open(3);assert.match(await text(".contrastBar"),/0,0001/)
 await open(1);await click(".tabs [data-tab=plots]");await p.check(".plotTools [type=checkbox]")
 await click("#viewHits");await p.waitForSelector("#geneTable tbody")
 assert.equal(await p.locator("#geneTable tbody tr").count(),2)
 const ids=async s=>(await download(s)).split("\n").slice(1).map(l=>l.split("\t")[0])
 assert.deepEqual(await ids("#saveMatches"),["DEMO_A","DEMO_E"])
 await click("#checkPage");await click("#resetGenes");await p.waitForSelector("[data-index='4']")
 assert.deepEqual(await ids("#saveSelection"),["DEMO_A","DEMO_E"])
 await click("[data-sort=padj]");await p.waitForSelector('[aria-sort=ascending]');await click("[data-sort=padj]");await p.waitForSelector('[aria-sort=descending]')
 assert.deepEqual(await ids("#saveMatches"),["DEMO_C","DEMO_B","DEMO_E","DEMO_A","DEMO_D"])
 await p.locator("#geneTable").scrollIntoViewIfNeeded();await shot("genes");await axe()
 await click(".tabs [data-tab=plots]");await p.locator("figure circle:visible").first().click();await p.waitForSelector("#geneTable tbody");assert.equal(await p.locator("#geneTable tbody tr").count(),1)
 await open(2);await click(".tabs [data-tab=studio]");await wait("#genePlot","design.json")
 assert(await p.isDisabled("#showExpression"))
 await click(".tabs [data-tab=genes]");await click("[data-index='6']");assert.deepEqual(await ids("#saveSelection"),["DEMO_A"])
 console.log("plot, TSV, selections OK")
 await click("#nav [data-nav=workflows]")
 await p.waitForSelector("#runList [data-run]");assert.equal(await p.locator("#runList [data-run]").count(),2)
 const load=(s)=>p.setInputFiles("#nativeFile",{name:"main.nf",mimeType:"text/plain",buffer:Buffer.from(s)})
 await p.waitForSelector("#reloadSource")
 await click("#reloadSource")
 await p.waitForFunction(()=>document.querySelector("#code").value.length>0)
 assert.equal(await p.isChecked("#trustScript"),false)
 await click(".nativeGrid summary")
 await p.fill("#nativeParams","{")
 await p.check("#trustScript");await click("#runNative")
 await wait("#nativeMessage","JSON invalides")
 assert.equal(await p.locator("#runList [data-run]").count(),2)
 await p.fill("#nativeParams","{}")
 await click(".nativeGrid summary")
 await load("workflow { }");await p.waitForFunction(()=>document.querySelector("#code").value.length>0)
 await click(".nativeGrid summary");await p.fill("#code","workflow { /* draft */ }");await p.fill("#nativeParams",'{"a":1}');await p.fill("#workDirectory","/tmp");await p.check("#trustScript")
 await p.waitForSelector("#reloadSource");await click("#reloadSource");await p.waitForSelector("#keepScript");await shot("protect");await click("#keepScript");assert.match(await p.inputValue("#code"),/draft/);assert.equal(await p.locator("[data-run][aria-current=true]").count(),1)
 await load("workflow { /* new */ }");await click("#keepScript")
 assert.match(await p.inputValue("#code"),/draft/);assert.equal(await p.inputValue("#workDirectory"),"/tmp")
 await load([47,47,233]);await wait("#nativeMessage","UTF-8")
 await load("workflow { /* new */ }");await click("#discardScript")
 await p.waitForFunction(()=>document.querySelector("#code").value.includes("new"));assert.equal(await p.inputValue("#nativeParams"),"{}");assert.equal(await p.isChecked("#trustScript"),false)
 await p.setViewportSize({width:680,height:495});await shot("small");assert(await p.locator("#code").evaluate(el=>el.clientWidth>300))
 await p.setViewportSize({width:1366,height:768})
 await click("#preferences");await click("#diagnose");await wait("#diagnosticStatus","contrôles")
 console.log(await text("#diagnosticStatus"))
 await click("details:has(#backup) > summary");await p.fill("#backupPath",t);await click("#backup");await wait("#backup","Créer le ZIP");await shot("inventory");await click("#backup");await wait("#transferInfo",".zip")
 const zip=(await text("#transferInfo")).split(" · ")[1];assert(fs.existsSync(zip))
 await click("details:has(#restorePath) > summary");await p.fill("#restorePath",zip);await click("#restoreLibrary");await wait("#transferInfo","confiance");await p.check("#trusted");await click("#restoreLibrary");await p.waitForSelector("#nextLibrary")
 await p.selectOption("#appearance","dark");await p.waitForSelector('html[data-theme=dark]')
 await Promise.all([p.waitForNavigation(),p.selectOption("#language","en")]);await p.waitForSelector("#nav button")
 assert.equal(await p.getAttribute("html","lang"),"en")
 await click("#preferences");await p.waitForSelector("#diagnose");await shot("en");await axe()
 await open(3);assert.match(await text(".contrastBar"),/0\.0001/);await click(".tabs [data-tab=genes]");await click("#significantOnly");await wait("#geneTable","DEMO_A")
 assert.deepEqual(await ids("#saveMatches"),["DEMO_A"])
 console.log("backup, restore, en, dark OK")
 assert.deepEqual(errs,[])
 }catch(e){if(p){console.log((await p.innerText('body')).slice(-750));await shotErr(p);};throw e}
 finally{if(browser)await browser.close();srv.kill()}
}
async function shotErr(p){await p.screenshot({path:t+"/err.png"})}
main().then(()=>{
 if(process.env.KEEP_SHOTS)console.log("Screenshots and test library",scratch)
 else fs.rmSync(scratch,{recursive:true,force:true})
}).catch(e=>{console.error("Test artifacts",scratch);console.error(e.message.replaceAll(token,"***"),e.stack.split('\n').filter(l=>l.includes("preview.cjs")));process.exitCode=1})

