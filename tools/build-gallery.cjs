"use strict";
const fs=require("node:fs"),assert=require("node:assert/strict");
const source=fs.readFileSync("index.html","utf8");
function replace(s,a,b){const i=s.indexOf(a);assert.ok(i>=0&&s.indexOf(a,i+a.length)<0,a);return s.slice(0,i)+b+s.slice(i+a.length);}
let page=replace(source,"<title>pi-radar</title>",'<title>pi-radar | Interactive UI gallery</title><meta http-equiv="Content-Security-Policy" content="default-src \u0027none\u0027; img-src data:; script-src \u0027unsafe-inline\u0027; style-src \u0027unsafe-inline\u0027; connect-src \u0027none\u0027; base-uri \u0027none\u0027; form-action \u0027none\u0027">');
page=replace(page,"</head>",'<style>.demo-banner{border:1px solid var(--line);border-radius:10px;padding:10px 12px;margin-top:14px;background:var(--panel);color:var(--text)}.demo-banner p{font-size:13px}.demo-choices{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}.demo-choices button{white-space:normal}</style></head>');
page=replace(page,'<section class="title">','<section class="demo-banner" aria-labelledby="demo-title"><h2 id="demo-title">pi-radar UI Gallery</h2><p>Try any layout with simulated targets. This page does not connect to a radar or save your choice.</p><div class="demo-choices buttons" id="demo-choices"></div></section><section class="title">');
const begin=page.indexOf("async function poll(){"),end=page.indexOf("function currentTheme()",begin);
assert.ok(begin>0&&end>begin);
page=page.slice(0,begin)+page.slice(end);
const a=page.indexOf("function saveAppearance(id){"),b=page.indexOf("function initAppearance(){",a);
assert.ok(a>0&&b>a);
page=page.slice(0,a)+"function saveAppearance(id){savedTheme=id;previewTheme=null;renderAppearance();}\n"+page.slice(b);
page=page.replace(/^  try\{const found=localStorage\.getItem\([^\n]+\n/m,'');
const storageStart=page.indexOf('// Plot preference storage is removed from the static gallery build.');
const storageEnd=page.indexOf('// End plot preference storage.',storageStart);
assert.ok(storageStart>=0&&storageEnd>storageStart);
page=page.slice(0,storageStart)+'function readPlotRotation(){return 0;}\nfunction writePlotRotation(){}\n'+page.slice(storageEnd+'// End plot preference storage.'.length);
const configStart=page.indexOf("const modeSwitch="),configEnd=page.indexOf("initAppearance();requestAnimationFrame(draw);poll();",configStart);
assert.ok(configStart>0&&configEnd>configStart);
page=page.slice(0,configStart)+`const modeSwitch=$('dual-switch');let demoDual=false;
function loadConfig(){modeSwitch.checked=demoDual;modeSwitch.disabled=false;text('config-feedback','Simulated sensors only.');}
modeSwitch.addEventListener('change',()=>{demoDual=modeSwitch.checked;selectDataView('dashboard');$('dashboard-tab').focus();});
`+page.slice(configEnd);
const demo=[
"let demoFrames=0;const demoEpoch=performance.now();",
"function animateDemo(){",
" const now=performance.now(),t=(now-demoEpoch)/1000;",
" const pairs=[[-1150+540*Math.sin(t*.78),2300+400*Math.cos(t*.67),Math.round(24*Math.sin(t*.67))],[1030+460*Math.cos(t*.83),3680+580*Math.sin(t*.53),Math.round(31*Math.cos(t*.53))]];",
" const targets=pairs.map(([x,y,s],i)=>({slot:i+1,x_mm:Math.round(x),y_mm:Math.round(y),speed_cm_s:s,distance_mm:Math.round(Math.hypot(x,y))}));",
" const front={status:'motion',live:true,age_s:0,frames:++demoFrames,targets}; apply({dual_enabled:demoDual,front,rear:demoDual?{...front,targets:targets.slice(1)}:{status:'disabled',live:false,age_s:null,frames:0,targets:[]}},now);",
" setTimeout(animateDemo,100);",
"}",
"initAppearance();",
"for(const id of ['desk','scope',...themeMap.keys()]){const b=document.createElement('button');b.type='button';b.dataset.demoLayout=id;b.textContent=nameOf(id);b.addEventListener('click',()=>saveAppearance(id));$('demo-choices').append(b);}",
"requestAnimationFrame(draw);animateDemo();"
].join("\n");
page=replace(page,"initAppearance();requestAnimationFrame(draw);poll();",demo);
assert.ok(!/(?:localStorage|sessionStorage|\/api\/|\bfetch\(|XMLHttpRequest|WebSocket|10\.10\.0\.)/.test(page));
fs.mkdirSync("release-gallery-draft",{recursive:true});
fs.writeFileSync("release-gallery-draft/index.html",page);
console.log("Static gallery draft generated using the exact app renderer; no sensor endpoint, fetch or browser storage.");
