'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict');
const live=fs.readFileSync('index.html','utf8'),demo=fs.readFileSync('release-gallery-draft/index.html','utf8');
function themes(source){
 const match=source.match(/<script type="application\/json" id="bundled-themes">([^<]+)<\/script>/);
 assert.ok(match,'missing bundled themes');return JSON.parse(match[1]);
}
const available=themes(demo);
assert.deepEqual(available,themes(live));
assert.equal(new Set(available.map(t=>t.id)).size,available.length);
assert.match(demo,/connect-src 'none'/);
assert.match(demo,/simulated targets/);
assert.doesNotMatch(demo,/\/api\/live|\bfetch\s*\(|XMLHttpRequest|WebSocket|localStorage|sessionStorage|<(script|img)\b[^>]*\bsrc\s*=/i);
console.log('Gallery verified: two original views and '+available.length+' bundled themes; no live data connection.');
