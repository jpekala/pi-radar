'use strict';
const fs=require('node:fs'),path=require('node:path');
const dir=__dirname, html=path.join(dir,'..','index.html');
const fields=['version','id','name','description','layout','mode','plot','palette'];
const cols=['bg','panel','plot','line','text','quiet','accent','good','button','card','grid','ink','target1','target2','target3','field'];
const layouts=['wide','side','wall','instrument','worksheet','dispatch','billboard'],modes=['light','dark'],plots=['grid','scope'];
const same=(o,k)=>o&&Object.getPrototypeOf(o)===Object.prototype&&Object.keys(o).length===k.length&&k.every(x=>Object.hasOwn(o,x));
const clean=(s,n)=>typeof s==='string'&&s.length>0&&s.length<=n&&!/[<>&\u0000-\u001f]/.test(s);
function validate(t,id){
 if(!same(t,fields)||t.version!==1||t.id!==id||['desk','scope'].includes(id)||!(/^[a-z][a-z0-9-]{1,39}$/).test(id)||!clean(t.name,40)||!clean(t.description,140)||!layouts.includes(t.layout)||!modes.includes(t.mode)||!plots.includes(t.plot)||!same(t.palette,cols)||!cols.every(k=>typeof t.palette[k]==='string'&&/^#[a-fA-F0-9]{6}$/.test(t.palette[k])))throw Error('Invalid theme: '+id);
 return t;
}
function run(){
 const list=fs.readdirSync(dir,{withFileTypes:true}).filter(e=>e.isDirectory()).map(e=>e.name).sort();
 if(!list.length||list.length>64)throw Error('Expected 1 to 64 bundled themes');
 const built=list.map(id=>{
  const f=path.join(dir,id,'theme.json'),st=fs.lstatSync(f);
  if(!st.isFile()||st.size>4096)throw Error('Invalid theme file: '+id);
  return validate(JSON.parse(fs.readFileSync(f,'utf8')),id);
 });
 const re=/(<script type="application\/json" id="bundled-themes">)[\s\S]*?(<\/script>)/g, old=fs.readFileSync(html,'utf8').replace(/\r\n/g,'\n');
 if([...old.matchAll(re)].length!==1)throw Error('Theme bundle marker missing or duplicated');
 const next=old.replace(re,(_m,a,b)=>a+JSON.stringify(built).replace(/</g,'\\u003c')+b);
 if(process.argv.includes('--check')){if(old!==next)throw Error('Theme bundle is stale; run node themes/build.cjs');}
 else fs.writeFileSync(html,next);
 console.log('Verified '+built.length+' bundled themes');
}
if(require.main===module)run();
module.exports={validate};
