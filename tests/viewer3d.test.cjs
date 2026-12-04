const {test} = require('node:test');
const assert = require('node:assert/strict');
const viewer = require('../frioporturnos/web/viewer3d.js');
const design={
 candidate:{door1_mm:20,divider_mm:10,body_mm:30},
 interiors_cm:[{length:40},{length:60}],
 loaded:[{id:'a',compartment:1,origin_cm:[1,2,3],size_cm:[2,2,2],priority:1},{id:'b',compartment:2,origin_cm:[4,5,6],size_cm:[2,2,2],priority:3}],
 temperature_series:{a:[{time:'2025-01-01T10:00:00',temperature_c:-20},{time:'2025-01-01T10:01:00',temperature_c:-10},{time:'2025-01-01T10:01:00',temperature_c:-8}]},
 events:[{type:'opening',time:'2025-01-01T10:02:00',compartment:1},{type:'delivery',time:'2025-01-01T10:02:00',package_id:'a'}]
};
const scenario={packages:[{id:'a',stop_id:'Primera',min_c:-30,max_c:-10},{id:'b',stop_id:'Segunda',min_c:-25,max_c:-15}]};
test('coordenadas de ambas cámaras incluyen puerta, divisor y paredes',()=>{
 assert.deepEqual(viewer.geometry(design,design.loaded[0]),[3,5,6]);
 assert.deepEqual(viewer.geometry(design,design.loaded[1]),[47,8,9]);
});
test('usa última muestra sin anticipación y respeta muestras simultáneas',()=>{
 const at=s=>viewer.clockValue('2025-01-01T'+s);
 assert.equal(viewer.sampleAt(design.temperature_series.a,at('09:59:59')),null);
 assert.equal(viewer.sampleAt(design.temperature_series.a,at('10:00:30')),-20);
 assert.equal(viewer.sampleAt(design.temperature_series.a,at('10:01:00')),-8);
 assert.equal(viewer.describe(design,scenario,design.loaded[0],'thermal',at('10:01:00')).label,'Fuera de rango');
 assert.equal(viewer.describe(design,scenario,design.loaded[1],'thermal',at('10:01:00')).label,'Sin dato');
});
test('entregas, leyenda y colores de parada corresponden al resultado',()=>{
 assert.equal(viewer.deliveryAt(design,'a'),viewer.clockValue('2025-01-01T10:02:00'));
 assert.equal(viewer.deliveryAt(design,'b'),null);
 const labels=viewer.legend(design,scenario,'stop');assert.deepEqual(labels.map(x=>x.label),['Primera','Segunda']);
 assert.equal(viewer.describe(design,scenario,design.loaded[0],'stop',0).color,labels[0].color);
 assert.equal(viewer.describe(design,scenario,design.loaded[1],'stop',0).color,labels[1].color);
});
test('fechas explícitas con desfase representan el mismo instante',()=>{
 assert.equal(viewer.clockValue('2025-01-01T04:00:00-06:00'),viewer.clockValue('2025-01-01T10:00:00Z'));
});

test('si WebGL falla, muestra perspectiva isométrica y conserva mensaje de alternativa',()=>{
 const {readFileSync}=require('node:fs');const {join}=require('node:path');const {runInNewContext}=require('node:vm');
 const source=readFileSync(join(__dirname,'../frioporturnos/web/app.js'),'utf8').replace(/\ninit\(\);\s*$/,'\n');
 const elements={
  'viewer-time':{value:'0'},'viewer-clock':{},'viewer-event':{},'viewer3d':{},'viewer-controls':{},'layout':{},'layout-caption':{},'layout-color':{value:'stop'},'package-selector':{value:'a'}
 };
 const fakeViewer={...viewer,Viewer:class{constructor(){throw new Error('WebGL no disponible')}}};
 const context={window:{addEventListener(){}},document:{getElementById:id=>elements[id]},FrioViewer3D:fakeViewer,Date,Number,Intl,console};
 const result=runInNewContext(source+`
 view={scenario:{packages:[]}};
 viewerStart=Date.parse('2025-01-01T10:00:00Z');
 let rendered=false; renderIsometric=()=>{rendered=true};
 const success=renderViewer({events:[],climate_profile:{}},[]);
 ({success,rendered})`,context);
 assert.equal(result.success,false);assert.equal(result.rendered,true);
 assert.equal(elements.viewer3d.hidden,true);assert.equal(elements['viewer-controls'].hidden,true);assert.equal(elements.layout.hidden,false);
 assert.match(elements['layout-caption'].textContent,/Vista 3D no disponible.*perspectiva isométrica/);
});

test('las dependencias del visor se publican localmente y no usan CDN',()=>{
 const {readFileSync,existsSync}=require('node:fs');const {join}=require('node:path');
 const web=join(__dirname,'../frioporturnos/web'),html=readFileSync(join(web,'index.html'),'utf8');
 const scripts=[...html.matchAll(/<script\s+src="([^"]+)"/g)].map(match=>match[1]);
 assert.ok(scripts.includes('/viewer3d.js'));assert.ok(scripts.includes('/vendor/three.min.js'));assert.ok(scripts.includes('/vendor/OrbitControls.js'));
 for(const src of scripts){assert.match(src,/^\/(?!\/)/);assert.ok(existsSync(join(web,src.slice(1))),src);}
});


test('al cerrar la vista 3D se liberan recursos y el cierre es idempotente',()=>{
 const {readFileSync}=require('node:fs');const {join}=require('node:path');const {runInNewContext}=require('node:vm');
 const source=readFileSync(join(__dirname,'../frioporturnos/web/app.js'),'utf8').replace(/\ninit\(\);\s*$/,'\n');
 const context={window:{addEventListener(){}},document:{getElementById:()=>({})},console};
 const result=runInNewContext(source+`
 let calls=0; layoutViewer={dispose(){calls++}};
 disposeLayoutViewer();disposeLayoutViewer();({calls,empty:layoutViewer===null})`,context);
 assert.equal(result.calls,1);assert.equal(result.empty,true);
 assert.match(source,/if\(!is3d\)disposeLayoutViewer\(\)/);
});

test('el resaltado de puertas identifica solo aperturas del instante seleccionado',()=>{
 const at=viewer.clockValue('2025-01-01T10:02:00');
 assert.deepEqual(viewer.doorsAt(design,at),[1]);
 assert.deepEqual(viewer.doorsAt(design,at+1000),[]);
 const both={events:[...design.events,{type:'opening',compartment:2,time:'2025-01-01T10:02:00'}]};
 assert.deepEqual(viewer.doorsAt(both,at),[1,2]);
});
