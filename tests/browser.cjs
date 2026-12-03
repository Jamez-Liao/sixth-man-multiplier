// Run with Playwright and a Chromium browser. Optional second argument is a running local Streamlit URL.
const fs = require("node:fs");
const path = require("node:path");
const {pathToFileURL} = require("node:url");
const assert = require("node:assert/strict");
const {chromium} = require("playwright");

const project = path.resolve(__dirname, "..");
const output = process.argv[2];
const streamlit = process.argv[3];
const pageFile = path.join(project, "dashboard", "index.html");
const {reference,contexts,models} = require("./comparison_reference.cjs");
if (output) fs.mkdirSync(output, {recursive:true});

async function geometry(frame) {
  return frame.evaluate(() => ({
    viewport: innerWidth, width: document.documentElement.scrollWidth,
    height: Math.ceil(document.body.getBoundingClientRect().height),
    panels: ["board", "focus"].map(id => {
      const r = document.getElementById(id).getBoundingClientRect();
      return {left:r.left, right:r.right, y:r.top};
    }), tableOverflow: document.querySelector(".table-scroll").scrollWidth - document.querySelector(".table-scroll").clientWidth
  }));
}
async function screenshot(page, name) {
  if (output) await page.screenshot({path:path.join(output,name+".png"),animations:"disabled"});
}

const modelInput = (page,id) => page.locator('input[name="comparison"][value="'+id+'"]');
const viewInput = (page,id) => page.locator('input[name="view"][value="'+id+'"]');
const statuses = [...new Set(reference.map(r=>r.label))].sort();
function locatePlayer(page,team,name) {return page.selectOption("#player",JSON.stringify([team,name]));}
function signed(x) {return x===null?"—":Math.abs(x)<.05?"0.0":(x<0?"−":"+")+Math.abs(x).toFixed(1);}
function selected(ref,{team="ALL",context="Overall",model="M2",supported=false,qualified=false,labels=[]}) {
  return ref.filter(r=>(team==="ALL"||r.team===team)&&r.context===context&&(!supported||r.supported)&&
    (!qualified||r[model].qualified===true)&&(!labels.length||labels.includes(r.label))).sort((a,b)=>{
      const x=a[model].net,y=b[model].net;
      if(x===null&&y!==null)return 1;
      if(y===null&&x!==null)return -1;
      return (y-x)||a.player.localeCompare(b.player,"en")||a.team.localeCompare(b.team,"en");
    });
}
async function boardPages(page,criteria) {
  const expected=selected(reference,criteria);
  const result=[];
  while(await page.locator("#prev").isEnabled()) await page.click("#prev");
  do {
    result.push(...await page.locator("#candidate-rows tr[data-pair]").evaluateAll(nodes=>nodes.map(e=>({
      id:e.dataset.pair,values:[...e.querySelectorAll("td[data-value]")].map(t=>t.textContent),
      evidence:e.querySelector(".badge").getAttribute("aria-label")
    }))));
    if(await page.locator("#next").isDisabled())break;
    await page.click("#next");
  } while(true);
  assert.equal(new Set(result.map(r=>r.id)).size,result.length,"Duplicate team-player rows");
  assert.deepEqual(result,expected.map(r=>({id:r.key,values:models.map(k=>signed(r[k].net)),evidence:r.label})));
  return result.length;
}
async function spot(page,team,name,net,off,def,ci,rankLine) {
  await page.selectOption("#team",team);
  await locatePlayer(page,team,name);
  assert.equal(await page.locator("#focus-player").innerText(),name);
  assert.deepEqual(await Promise.all(["net","off","def"].map(k=>page.locator("#focus-"+k).innerText())),[net,off,def]);
  assert.equal(await page.locator("#ci-value").innerText(),ci);
  assert.match(await page.locator("#rank-change").innerText(),rankLine);
  assert.match(await page.locator("#insight-text").innerText(),new RegExp(name.replace(/[.*+?^{}()|[\]\\]/g,"\\$&")));
}
async function main() {
  const browser = await chromium.launch({headless:true, executablePath:process.env.CHROMIUM_PATH || undefined,
    args:["--disable-background-networking","--disable-component-update","--no-first-run"]});
  try {
    const context = await browser.newContext({viewport:{width:1440,height:900},deviceScaleFactor:1,reducedMotion:"reduce"});
    const errors=[],remote=[];
    await context.route(/^https?:\/\//,route=>{
      const dest=new URL(route.request().url());
      if(!["localhost","127.0.0.1","[::1]"].includes(dest.hostname)){remote.push(dest.origin);return route.abort();}
      return route.continue();
    });
    const page=await context.newPage();
    page.on("pageerror",e=>errors.push(String(e)));
    await page.goto(pathToFileURL(pageFile).href);
    await page.evaluate(()=>document.fonts.ready);
    assert(await modelInput(page,"M2").isChecked() && await viewInput(page,"all").isChecked());
    assert.equal(await page.locator("#advanced-toggle").getAttribute("aria-expanded"),"false");
    assert.equal(await page.locator("#count-chip").innerText(),"278 candidates");
    assert.equal(await page.locator("#focus-net").innerText(),"+16.7");
    await screenshot(page,"league");
    await viewInput(page,"supported").check();
    assert.equal(await page.locator("#count-chip").innerText(),"16 supported signals");
    const directionalPool=selected(reference,{supported:true});
    const portis=directionalPool.find(r=>r.team==="MIL"&&r.player==="Bobby Portis");
    const position=model=>1+directionalPool.filter(r=>r[model].net>portis[model].net).length;
    assert.equal(await page.locator("#rank-change").innerText(),
      "Basic rank #"+position("M0")+" → Adjusted rank #"+position("M2")+" · of "+directionalPool.length);
    await screenshot(page,"supported-signals");
    assert.equal(await boardPages(page,{supported:true}),16);
    assert(selected(reference,{supported:true}).some(r=>r.direction==="Positive Evidence"));
    assert(selected(reference,{supported:true}).some(r=>r.direction==="Negative Evidence"));
    await page.click("#reset");
    await spot(page,"MIL","Bobby Portis","+16.7","+10.2","+6.5","[+4.9, +33.1]",/Basic rank #5.*Adjusted rank #2.*of 8/);
    await screenshot(page,"milwaukee");
    await modelInput(page,"M0").check();
    assert.equal(await page.locator("#focus-net").innerText(),"−1.2");
    assert(await page.locator("#signal-scope").isVisible());
    assert.equal(await page.locator("#focus-def").innerText(),"−3.9");
    assert.equal(await page.locator("#sample-label").innerText(),"Eligible possessions");
    await modelInput(page,"M1").check();
    assert.equal(await page.locator("#focus-net").innerText(),"+16.0");
    assert.equal(await page.locator("#focus-def").innerText(),"+6.9");
    assert.equal(await page.locator("#sample-label").innerText(),"Matched possessions");
    await modelInput(page,"M2").check();
    await spot(page,"MEM","Jock Landale","−11.3","+2.0","−13.3","[−35.1, +17.1]",/Basic rank #8.*Adjusted rank #10.*of 10/);
    assert.match(await page.locator("#insight-text").innerText(),/Defensive impact/);
    await screenshot(page,"memphis-landale");
    await spot(page,"GSW","De'Anthony Melton","+19.2","+15.6","+3.6","[−1.8, +50.2]",/Basic rank #1.*Adjusted rank #1.*of 10/);
    assert.equal(await page.locator("#focus-evidence .badge").getAttribute("aria-label"),"Inconclusive");
    assert.match(await page.locator("#insight-text").innerText(),/spans zero/);
    await screenshot(page,"golden-state");
    await page.click("#advanced-toggle"); await page.check("#qualified");
    assert.equal(await page.locator("#focus-player").innerText(),"De'Anthony Melton");
    await viewInput(page,"supported").check();
    assert.equal(await page.locator("#player option").evaluateAll(os=>os.some(o=>o.textContent.includes("Melton"))),false);
    assert.equal(await page.inputValue("#player"),"");
    await page.click("#reset");
    await spot(page,"HOU","Clint Capela","+6.5","−0.4","+6.9","[−5.1, +20.1]",/Basic rank #2.*Adjusted rank #1.*of 8/);
    await page.click("#reset");
    await locatePlayer(page,"MEM","Jock Landale");
    assert.match(await page.locator("#rank-change").innerText(),/Basic rank #208.*Adjusted rank #238.*of 278/);
    for(const model of models){
      await modelInput(page,model).check();
      assert.equal(await page.locator('th[data-metric="'+model+'"]').getAttribute("aria-sort"),"descending");
      assert.equal(await boardPages(page,{model}),278);
    }
    await page.selectOption("#context","Trailing");
    assert.equal(await boardPages(page,{context:"Trailing"}),278);
    await page.click("#advanced-toggle");
    assert.deepEqual((await page.locator("#status-options input").evaluateAll(ns=>ns.map(e=>e.value))).sort(),statuses);
    await page.check("#qualified");
    assert.equal(await page.locator("#count-chip").innerText(),"239 sample-qualified candidates");
    await boardPages(page,{context:"Trailing",qualified:true});
    await modelInput(page,"M0").check();
    assert(await page.locator("#qualified").isDisabled()); assert(!(await page.locator("#qualified").isChecked()));
    assert.match(await page.locator("#board-units").innerText(),/Basic sample screen is available for Overall only/);
    assert.equal(await page.locator("#count-chip").innerText(),"278 candidates");
    await page.selectOption("#context","Overall");
    assert(await page.locator("#qualified").isChecked());
    assert.equal(await page.locator("#count-chip").innerText(),"277 sample-qualified candidates");
    await boardPages(page,{model:"M0",qualified:true});
    await page.selectOption("#context","Trailing"); await modelInput(page,"M1").check();
    const status = label=>page.locator("#status-options input").filter({visible:true}).locator("xpath=..").filter({hasText:label}).locator("input");
    await status("Limited Evidence").check(); await status("Consistent Exploratory Evidence").check();
    assert.equal(await boardPages(page,{model:"M1",context:"Trailing",qualified:true,labels:["Limited Evidence","Consistent Exploratory Evidence"]}),20);
    await viewInput(page,"supported").check();
    assert.equal(await boardPages(page,{model:"M1",context:"Trailing",supported:true,qualified:true,labels:["Limited Evidence","Consistent Exploratory Evidence"]}),20);
    await page.click("#clear-advanced"); await status("Inconclusive").check();
    assert.equal(await boardPages(page,{model:"M1",context:"Trailing",supported:true,labels:["Inconclusive"]}),0);
    assert(await page.locator("#player").isDisabled() && await page.locator("#focus-content").isHidden());
    assert.match(await page.locator("#insight-text").innerText(),/No team-player pairs/);
    await page.click("#clear-advanced"); await page.selectOption("#context","Overall");
    await page.selectOption("#team","CHA"); await status("Stronger Evidence").check();
    await locatePlayer(page,"CHA","Tre Mann");
    assert(await page.locator("#rank-change").isHidden());
    assert.equal(await page.locator("#count-chip").innerText(),"1 CHA supported signal");
    await page.click("#reset"); await page.selectOption("#player","");
    assert.match(await page.locator("#insight-text").innerText(),/Of 278 Adjusted net intervals/);
    assert(await page.locator("#focus-prompt").isVisible());
    await page.click("#reset"); await page.click("#methods-open");
    assert(await page.locator("#methods").evaluate(e=>e.open));
    await page.keyboard.press("Escape"); assert(!(await page.locator("#methods").evaluate(e=>e.open)));
    await page.click("#locate"); assert.equal(await page.locator("tr.selected .player-button").innerText(),"Bobby Portis");
    const other=page.locator("#candidate-rows tr:not(.selected) .player-button").first(); await other.focus(); await page.keyboard.press("Enter");
    assert.equal(await page.locator("tr.selected .player-button:focus").getAttribute("aria-pressed"),"true");
    await page.click("#reset");
    const allThemes = await page.locator("#team option").evaluateAll(ns=>ns.map(n=>n.value).filter(v=>v!=="ALL"));
    const palettes=new Set();
    for(const t of allThemes){
      await page.selectOption("#team",t); assert.match(await page.locator("#hero-scope").innerText(),new RegExp("^"+t));
      palettes.add(await page.evaluate(()=>document.documentElement.style.getPropertyValue("--field")));
      assert((await page.locator(".team-cell").allTextContents()).every(x=>x===t));
    }
    assert.equal(palettes.size,30);
    await page.click("#reset");
    const checked=await page.evaluate(({records,models,contexts})=>{
      const get=id=>document.getElementById(id);
      const change=(id,val)=>{const x=get(id);x.value=val;x.dispatchEvent(new Event("change",{bubbles:true}));};
      const display=x=>x===null?"—":Math.abs(x)<.05?"0.0":(x<0?"−":"+")+Math.abs(x).toFixed(1);
      let tested=0,missing=0;
      for(const scope of contexts) {
        change("context",scope);
        for(const model of models) {
          document.querySelector('input[name="comparison"][value="'+model+'"]').click();
          for(const ref of records.filter(r=>r.context===scope)) {
            change("player",ref.key);
            const s=ref[model], expect={"focus-player":ref.player,"focus-team":ref.team,"focus-net":display(s.net),
              "focus-off":display(s.offense),"focus-def":display(s.defense),
              "ci-value":s.net!==null&&s.low!==null&&s.high!==null?"["+display(s.low)+", "+display(s.high)+"]":"—"};
            for(const [id,text] of Object.entries(expect)) if(get(id).textContent!==text)
              throw Error([model,scope,ref.key,id,text,get(id).textContent].join(" / "));
            if(get("focus-evidence").firstChild.getAttribute("aria-label")!==ref.label)throw Error("Evidence mismatch");
            const counts=[...get("sample-rows").querySelectorAll("td")].map(c=>c.textContent.replaceAll(",",""));
            if(JSON.stringify(counts)!==JSON.stringify(s.sample.map(v=>v===null?"—":String(v))))throw Error("Sample mismatch "+ref.key);
            if(s.net===null){missing++;if(!get("ci-plot").hidden)throw Error("Suppressed interval displayed");}
            tested++;
          }
        }
      }
      return {tested,missing};
    },{records:reference,models,contexts});
    assert.deepEqual(checked,{tested:3336,missing:234});
    await page.click("#reset"); await page.selectOption("#team","MIL"); await locatePlayer(page,"MIL","Bobby Portis");
    for (const w of [1440,1366,1280,1024,940,820,700,680,390,360,320]) {
      await page.setViewportSize({width:w,height:w>900?900:844});
      const layout=await geometry(page); assert(layout.width<=w && layout.tableOverflow<=1,JSON.stringify(layout));
      assert(layout.panels.every(p=>p.left>=0&&p.right<=w+1),JSON.stringify(layout));
      if(w===390)await screenshot(page,"mobile");
    }
    await page.setViewportSize({width:1440,height:900});
    if(streamlit){
      const host=await context.newPage(); host.on("pageerror",e=>errors.push(String(e))); await host.goto(streamlit);
      const iframe=host.locator('iframe[title*="reserve_candidate_board"]');
      await iframe.waitFor({timeout:30000});
      const frame=host.frameLocator('iframe[title*="reserve_candidate_board"]');
      await frame.locator("#focus-net").waitFor({timeout:30000});
      assert.equal(await frame.locator("#focus-net").innerText(),"+16.7");
      await modelInput(frame,"M1").check(); assert.equal(await frame.locator("#focus-net").innerText(),"+16.0");
      await viewInput(frame,"supported").check(); assert.equal(await frame.locator("#count-chip").innerText(),"16 supported signals");
      await frame.locator("#advanced-toggle").click(); await frame.locator("#qualified").check();
      for(const width of [1440,390]){
        await host.setViewportSize({width,height:900});
        await host.waitForFunction(()=>{const f=document.querySelector('iframe[title*="reserve_candidate_board"]');
          return f?.contentDocument?.body && Math.abs(f.getBoundingClientRect().height-f.contentDocument.body.getBoundingClientRect().height)<3;});
        const fr=await(await iframe.elementHandle()).contentFrame(),layout=await geometry(fr);
        assert(layout.width<=width+1); assert((await iframe.boundingBox()).y<6);
      }
    }
    assert.deepEqual(errors,[]); assert.deepEqual(remote,[]);
    console.log(JSON.stringify({...checked,teams:allThemes.length,overallSupported:16,observedStatuses:statuses,
      renderers:streamlit?["offline","Streamlit"]:["offline"],screenshots:output?["league","supported-signals","milwaukee","memphis-landale","golden-state"]:[]},null,2));
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
