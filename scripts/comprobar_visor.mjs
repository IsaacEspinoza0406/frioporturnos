/* Ensayo de un Chrome efímero ya iniciado bajo el bloqueo de red de macOS; Node 22 sin paquetes. */
import assert from 'node:assert/strict';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {setTimeout as pause} from 'node:timers/promises';
import {resolve} from 'node:path';

const [profile, port='18792', outArg, mode='webgl'] = process.argv.slice(2);
assert.ok(profile && outArg && ['webgl','svg'].includes(mode), 'Uso: perfil Chrome, puerto web, salida, webgl|svg');
const out=resolve(outArg);
await mkdir(out,{recursive:true});
const base='http://127.0.0.1:'+port;
const devPort=(await readFile(resolve(profile,'DevToolsActivePort'),'utf8')).split('\n')[0];
const dev='http://127.0.0.1:'+devPort;
const browser=await (await fetch(dev+'/json/version')).json();
const tabs=await (await fetch(dev+'/json/list')).json();
const tab=tabs.find(t=>t.type==='page');
assert.ok(tab,'Se requiere una pestaña nueva de Chrome efímero');
const ws=new WebSocket(tab.webSocketDebuggerUrl);
await new Promise((ok,no)=>{ws.addEventListener('open',ok,{once:true});ws.addEventListener('error',no,{once:true});});
let seq=0;
const waits=new Map(), urls=new Set(), errors=[], responses=new Map(), violations=[];
ws.addEventListener('message',({data})=>{
 const msg=JSON.parse(data);
 if(msg.id){const wait=waits.get(msg.id);waits.delete(msg.id);
  if(msg.error)wait?.no(new Error(msg.error.message));else wait?.ok(msg.result);return;}
 if(msg.method==='Network.requestWillBeSent') urls.add(msg.params.request.url);
 if(msg.method==='Network.responseReceived') responses.set(msg.params.response.url,msg.params.response);
 if(msg.method==='Runtime.exceptionThrown') errors.push(msg.params.exceptionDetails.text);
 if(msg.method==='Audits.issueAdded' && msg.params.issue.code==='ContentSecurityPolicyIssue') violations.push(msg.params.issue);
});
function send(method,params={}){
 return new Promise((ok,no)=>{waits.set(++seq,{ok,no});ws.send(JSON.stringify({id:seq,method,params}));});
}
async function run(expression){
 const reply=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,userGesture:true});
 if(reply.exceptionDetails) throw new Error(reply.result.description||reply.exceptionDetails.text);
 return reply.result.value;
}
async function wait(expression,ms=20000){
 const t=Date.now();
 while(Date.now()-t<ms){if(await run(expression))return;await pause(70);}
 throw new Error('No se observó: '+expression+'; '+await run('document.querySelector("#job-monitor")?.innerText'));
}
const q=id=>'document.getElementById('+JSON.stringify(id)+')';
const click=id=>run(q(id)+'.click()');
const select=(id,v)=>run('(()=>{const e='+q(id)+';e.value='+JSON.stringify(v)+';if(!e.value)throw Error("opción no disponible");e.dispatchEvent(new Event("change"));})();');
const internal=async selector=>run('document.querySelector('+JSON.stringify(selector)+')?.textContent');
const shot=async (name,selector)=>{
 if(selector) await run('document.querySelector('+JSON.stringify(selector)+').scrollIntoView({block:"start"}); window.scrollBy(0,-58)');
 const img=await send('Page.captureScreenshot',{format:'png',captureBeyondViewport:false});
 await writeFile(resolve(out,name),Buffer.from(img.data,'base64'));
};
try{
 await send('Runtime.enable');await send('Network.enable');await send('Audits.enable');await send('Page.enable');
 await send('Emulation.setDeviceMetricsOverride',{width:1280,height:960,deviceScaleFactor:1,mobile:false});
 await send('Page.navigate',{url:base+'/'});
 await wait('document.querySelector("#scenario-choice option") && document.querySelector("#origin").textContent.toUpperCase().includes("GUARDAD")');
 await send('Page.bringToFront');
 await run(q('nav-execute')+'.focus()');
 assert.equal(await run('document.activeElement.id'),'nav-execute');
 await send('Input.dispatchKeyEvent',{type:'rawKeyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
 await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
 assert.equal(await run('document.activeElement.id'),'nav-results');
 await send('Input.dispatchKeyEvent',{type:'rawKeyDown',key:'Tab',code:'Tab',modifiers:8,windowsVirtualKeyCode:9});
 await send('Input.dispatchKeyEvent',{type:'keyUp',key:'Tab',code:'Tab',modifiers:8,windowsVirtualKeyCode:9});
 assert.equal(await run('document.activeElement.id'),'nav-execute');
 await send('Input.dispatchKeyEvent',{type:'keyDown',key:' ',code:'Space',text:' ',unmodifiedText:' ',
                                      windowsVirtualKeyCode:32,nativeVirtualKeyCode:49});
 await send('Input.dispatchKeyEvent',{type:'keyUp',key:' ',code:'Space',windowsVirtualKeyCode:32,nativeVirtualKeyCode:49});
 await wait(q('nav-execute')+'.getAttribute("aria-pressed")==="true"',2000);
 await run('document.querySelector("#scenario-browser summary").click()');
 await select('scenario-pair','07 · Acomodo y puertas');
 assert.equal(await run(q('scenario-choice')+'.value'),'dos-paradas-dos-compartimentos');
 await click('scenario-load');
 assert.match(await internal('#scenario-loaded-title'),/Dos paradas/);
 await click('nav-execute');
 await click('custom-run');
 await wait('document.querySelector("#origin").textContent.toUpperCase().includes("NUEVA")');
 if (await run('!'+q('view-new-result')+'.hidden')) await click('view-new-result');
 await wait('!document.querySelector("#results-panel").hidden && document.querySelector("#layout svg")');
 await select('design-selector','2');
 assert.match(await internal('#unloading-note'),/barrido axial libre/);
 await run('document.querySelector("#unloading-sequence").closest("details").open=true');
 const removals=await run('[...document.querySelectorAll("#unloading-sequence tbody tr")].map(r=>r.innerText)');
 assert.equal(removals.length,2);assert.match(removals[0],/Parada-A.*C1/s);assert.match(removals[1],/Parada-B.*C2/s);
 assert.match(await internal('#thermal-chart svg'),/Temperatura °C/);
 assert.match(await internal('#history-chart svg'),/Generación/);
 assert.match(await internal('#run-summary'),/3 de 3/);
 await shot('panel-2d-'+mode+'.png','#detail-section');
 if(mode==='webgl') {
  await shot('grafica-termica.png','#thermal-chart');
  await shot('grafica-aptitud.png','#history-title');
 }
 await select('layout-view','3d');
 if(mode==='webgl'){
  await wait('document.querySelector("#viewer3d:not([hidden]) canvas")?.width>0');
  assert.ok(await run('Boolean(document.querySelector("#viewer3d canvas").getContext("webgl2") || document.querySelector("#viewer3d canvas").getContext("webgl"))'));
  await shot('panel-webgl-cargado.png','#viewer-controls');
  await run(q('viewer-stop')+'.selectedIndex=2;'+q('viewer-stop')+'.dispatchEvent(new Event("change"))');
  assert.match(await internal('#viewer-event'),/apertura C2.*entrega Pedido-02/);
  await shot('panel-webgl.png','#viewer-controls');
 }else{
  await wait('document.querySelector("#layout:not([hidden]) svg")');
  assert.match(await internal('#layout-caption'),/Vista 3D no disponible.*perspectiva isométrica/);
  assert.equal(await run(q('viewer3d')+'.hidden'),true);
  await shot('panel-respaldo-svg.png','#layout');
 }
 await send('Page.setDownloadBehavior',{behavior:'allow',downloadPath:out});
 const dl=await run(q('download')+'.href');
 await click('download');
 const file=resolve(out,'frioporturnos-new-custom.json');
 let downloaded;
 for(let tries=0;tries<70&&!downloaded;tries++){
  try {downloaded=JSON.parse(await readFile(file,'utf8'));} catch {await pause(100);}
 }
 assert.equal(downloaded?.origin,'new');
 assert.equal(downloaded.displayed_selection.design,'2');
 assert.equal(downloaded.report.finalists[2].evaluation.unloading.removals.length,2);
 async function limited(seed,status){
  await click('nav-execute');
  for(const [id,v] of [['custom-budget',1],['custom-seed',seed]]) {
   await run(q(id)+'.value='+v+';'+q(id)+'.dispatchEvent(new Event("input",{bubbles:true}));');
  }
  await click('custom-run');
  await wait(q('run-summary')+'.textContent.includes('+JSON.stringify(status)+')');
  return internal('#run-summary');
 }
 const partial=await limited(5,'Selección parcial: 1 de 3');
 const empty=await limited(7,'Sin finalistas: 0 de 3');

 for(const path of ['/','/vendor/three.min.js','/vendor/OrbitControls.js']){
  const r=responses.get(base+path);
  assert.equal(r?.status,200);
  const key=Object.keys(r.headers).find(k=>k.toLowerCase()==='content-security-policy');
  assert.match(r.headers[key],/script-src 'self';.*connect-src 'self'/);
 }
 assert.deepEqual([...urls].filter(url=>!url.startsWith(base+'/')&&!url.startsWith('data:')),[]);
 assert.deepEqual(errors,[]);
 assert.deepEqual(violations,[]);
 const result={mode,browser:browser.Browser,three:await run('THREE.REVISION'),keyboard:'Tab y Mayús+Tab movieron el foco; Espacio abrió Ejecutar',partial,empty,
               webglRendered:mode==='webgl',fallbackSvg:mode==='svg',removals,downloaded:dl,
               requestPaths:[...urls].filter(url=>url.startsWith(base+'/')).map(url=>new URL(url).pathname),exceptions:errors,cspViolations:violations};
 await writeFile(resolve(out,'visor-'+mode+'.json'),JSON.stringify(result,null,2)+'\n');
 console.log(result);
}finally{ws.close();}
