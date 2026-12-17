const fs=require('fs'),vm=require('vm'),assert=require('node:assert/strict');
const html=fs.readFileSync('index.html','utf8');
const js=html.match(/<script>([\s\S]+?)<\/script>/)[1];
const els={},events={},memory=new Map(),transforms=[],labels=[],noop=()=>{};
const ctx=new Proxy({transform:(...m)=>transforms.push(m),fillText:(text)=>labels.push(text)},{get:(o,k)=>o[k]??noop});
class El {
 constructor(){this.children=[];this.style={setProperty:noop,removeProperty:noop};this.dataset={};this.handlers={};this.textContent='';this.clientWidth=390;this.clientHeight=360;this.classList={toggle:noop}}
 append(...xs){for(const x of xs){x.parent=this;this.children.push(x)}}
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this)}
 get firstChild(){return this.children[0]}
 get lastElementChild(){return this.children.at(-1)}
 replaceChildren(...xs){this.children=[];this.append(...xs)}
 focus(){}
 getContext(){return ctx}
 addEventListener(k,f){this.handlers[k]=f}
 setAttribute(k,v){this[k]=v}
}
const document={body:new El(),documentElement:new El(),fullscreenElement:null,getElementById:id=>els[id]??(els[id]=new El()),createElement:()=>new El(),addEventListener:(k,v)=>events[k]=v};
document.documentElement.requestFullscreen=async()=>{document.fullscreenElement=document.documentElement;events.fullscreenchange()};
document.exitFullscreen=async()=>{document.fullscreenElement=null;events.fullscreenchange()};
const vmc=vm.createContext({document,window:{scrollTo:noop},location:{hash:""},localStorage:{getItem:k=>memory.get(k)??null,setItem:(k,v)=>memory.set(k,v)},matchMedia:()=>({matches:false}),performance:{now:()=>2000},requestAnimationFrame:noop,devicePixelRatio:2,AbortController,setTimeout:noop,clearTimeout:noop,fetch:()=>new Promise(()=>{})});
function run(s){return vm.runInContext(s,vmc)}
for(const side of ['front','rear'])document.getElementById('meridian-'+side+'-columns').append(...Array.from({length:4},()=>new El()));
run(js);
const data={live:true,age_s:.05,frames:1,targets:[{slot:1,x_mm:-782,y_mm:1713,speed_cm_s:-16,distance_mm:1883},{slot:2,x_mm:690,y_mm:3170,speed_cm_s:31,distance_mm:3244}]};
const apply=(d,t)=>run('apply('+JSON.stringify({dual_enabled:false,front:{status:d.live?(d.targets.length?'motion':'quiet'):'stale',...d},rear:{live:false,targets:[]}})+','+t+');draw('+t+')');
(async()=>{
apply(data,1000);assert.equal(els['link-text'].textContent,'Motion');assert.equal(els.count.textContent,'2');assert.equal(els.targets.children.length,2);assert.equal(els['target-strip'].hidden,false);assert.equal(els.empty.hidden,true);
assert.equal(els.targets.children[0].children[1].children[0].textContent,'1.88 m');
assert.equal(els['rotation-status'].textContent,'0°');
assert.equal(els['reset-rotation'].disabled,true);
const rotate=els['plot-rotate'].handlers.click;
for(const [deg,m] of [[90,[0,1,-1,0,390,0]],[180,[-1,0,0,-1,390,360]],[270,[0,-1,1,0,0,360]],[0,null]]){
  rotate();assert.equal(els['rotation-status'].textContent,deg+'°');
  transforms.length=0;labels.length=0;run('draw(1020)');assert.equal(labels.filter(x=>x==='SENSOR').length,1);assert.ok(labels.includes('T01')&&labels.includes('T02'));assert.deepEqual(transforms.at(-1)??null,m);
}
rotate();assert.equal(run('readPlotRotation()'),1);
els['reset-rotation'].handlers.click();assert.equal(run('readPlotRotation()'),0);
memory.set('pi-radar.rotation.v1','malformed');assert.equal(run('readPlotRotation()'),0);
rotate();
els['raw-tab'].handlers.click();assert.equal(els['dashboard-panel'].hidden,true);assert.equal(els['raw-panel'].hidden,false);assert.deepEqual(JSON.parse(els['raw-json'].textContent),{status:'motion',...data});
apply({...data,frames:2},1100);assert.equal(JSON.parse(els['raw-json'].textContent).frames,2);
els['dashboard-tab'].handlers.click();assert.equal(els['raw-panel'].hidden,true);assert.equal(els['dashboard-panel'].hidden,false);
els.feet.handlers.click();assert.equal(els.targets.children[0].children[1].children[0].textContent,'6.18 ft');
els.meters.handlers.click();assert.equal(els.targets.children[0].children[1].children[1].textContent,'-0.16 m/s');
apply({...data,frames:11},2000);assert.equal(els.rate.textContent,'10.0 Hz');
els.trails.handlers.click();assert.equal(els.trails['aria-pressed'],'false');assert.equal(run('trails.size'),0);
await els.mode.handlers.click();assert.equal(els.heading.textContent,'Meridian');assert.equal(run('view'),'meridian-scope');assert.ok(document.fullscreenElement);
run('draw(2100)');await document.exitFullscreen();assert.equal(els.heading.textContent,'Meridian');
document.documentElement.requestFullscreen=async()=>{throw Error('unavailable')};
await els.mode.handlers.click();assert.equal(els.heading.textContent,'Meridian');events.keydown({key:'Escape'});assert.equal(run('view'),'desk');assert.equal(els.heading.textContent,'Meridian');
apply({...data,frames:12,targets:[]},2200);assert.equal(els['empty-title'].textContent,'Radar ready');assert.equal(els['targets'].hidden,true);assert.equal(els['desk-empty'].hidden,false);assert.equal(els.empty.hidden,false);assert.equal(els.count.textContent,'0');
apply({...data,frames:12,age_s:2.1,live:false},4300);assert.equal(els['link-text'].textContent,'Stale · unavailable');assert.equal(els.targets.children.length,0);assert.equal(els['empty-title'].textContent,'Signal lost');
apply({...data,frames:1},4600);assert.equal(els.count.textContent,'2');assert.equal(els.rate.textContent,'—');
els['raw-tab'].handlers.click();run('signalLost()');assert.equal(els.targets.children.length,0);assert.equal(els['raw-json'].textContent,'Radar data unavailable.');
const dual={dual_enabled:true,front:data,rear:{...data,targets:[data.targets[0]]}};
run('apply('+JSON.stringify(dual)+',5000)');
assert.equal(els['rear-status'].textContent,'Rear: Motion');assert.deepEqual(JSON.parse(els['raw-rear'].textContent),dual.rear);
assert.equal(run("targets.find(p=>p.sensor==='rear').y_mm"),-data.targets[0].y_mm);
apply(data,5100);assert.equal(run("targets.some(p=>p.sensor==='rear')"),false);
console.log('PASS: two synthetic targets, units, observed frame rate, trails, canvas draw, fullscreen and escape, fallback, zero vs stale, recovery, and read-only raw JSON')
})().catch(e=>{console.error(e);process.exitCode=1});
