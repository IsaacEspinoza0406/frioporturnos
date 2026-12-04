/* Visor local de resultados. Three.js r147 y OrbitControls se sirven desde vendor/. */
'use strict';
(function(root){
 const colors=['#59c4b1','#f0a45d','#89afe9','#dd8398','#d7c86e','#a990d5','#80b982','#e98b6a'];
 const clockValue=t=>Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/.test(t)?t:t+'Z');
 const definition=(scenario,id)=>(scenario.packages||[]).find(p=>p.id===id);
 function sampleAt(rows, time){
  // Se toma la última muestra en o antes del instante, también ante marcas repetidas.
  let found=null;
  for(const row of rows||[]){const t=clockValue(row.time);if(Number.isFinite(t)&&t<=time&&(!found||t>=found.time))found={time:t,value:row.temperature_c};}
  return found && Number.isFinite(found.value)?found.value:null;
 }
 function doorsAt(design,time){
  return [...new Set((design.events||[]).filter(e=>e.type==='opening'&&clockValue(e.time)===time)
   .map(e=>e.compartment))].sort();
 }
 function deliveryAt(design,id){const event=(design.events||[]).find(e=>e.type==='delivery'&&e.package_id===id);return event?clockValue(event.time):null;}
 function keys(design,scenario,mode){
  if(mode==='thermal')return ['Dentro de rango','Fuera de rango','Sin dato'];
  const values=(design.loaded||[]).map(p=>mode==='priority'?String(p.priority):String(definition(scenario,p.id)?.stop_id??'Sin parada'));
  return [...new Set(values)].sort((a,b)=>mode==='priority'?Number(a)-Number(b)||a.localeCompare(b):a.localeCompare(b));
 }
 function describe(design,scenario,p,mode,time){
  const d=definition(scenario,p.id), temp=sampleAt(design.temperature_series?.[p.id],time);
  let label;
  if(mode==='thermal')label=temp==null||!d||!Number.isFinite(d.min_c)||!Number.isFinite(d.max_c)?'Sin dato':temp<d.min_c||temp>d.max_c?'Fuera de rango':'Dentro de rango';
  else label=mode==='priority'?String(p.priority):String(d?.stop_id??'Sin parada');
  const labels=keys(design,scenario,mode);
  const color=mode==='thermal'?({'Dentro de rango':'#59c4b1','Fuera de rango':'#ed7c69','Sin dato':'#9da5a2'}[label]):colors[Math.max(0,labels.indexOf(label))%colors.length];
  return {label,color,temp,stop:d?.stop_id??'Sin parada',min:d?.min_c,max:d?.max_c};
 }
 function legend(design,scenario,mode){return keys(design,scenario,mode).map((label,i)=>({label,color:mode==='thermal'?['#59c4b1','#ed7c69','#9da5a2'][i]:colors[i%colors.length]}));}
 function geometry(design,p){
  const c=design.candidate, b=c.body_mm/10, d=c.divider_mm/10;
  const start1=c.door1_mm/10,start2=start1+design.interiors_cm[0].length+d;
  return [(p.compartment===1?start1:start2)+p.origin_cm[0], b+p.origin_cm[1], b+p.origin_cm[2]];
 }
 class Viewer {
  constructor(container,onSelect){
   if(!root.THREE||!root.THREE.OrbitControls)throw new Error('No se encontró la biblioteca 3D local.');
   const T=root.THREE;this.T=T;this.container=container;this.onSelect=onSelect;this.pick=[];
   this.renderer=new T.WebGLRenderer({antialias:true,alpha:false});this.renderer.setPixelRatio(Math.min(root.devicePixelRatio||1,2));this.renderer.setClearColor(0x171b1b);
   this.container.replaceChildren(this.renderer.domElement);this.scene=new T.Scene();
   this.camera=new T.PerspectiveCamera(38,1,0.1,10000);this.controls=new T.OrbitControls(this.camera,this.renderer.domElement);this.controls.addEventListener('change',()=>this.draw());
   this.scene.add(new T.HemisphereLight(0xffffff,0x43505a,1.3));const light=new T.DirectionalLight(0xffffff,.7);light.position.set(2,4,3);this.scene.add(light);
   this.content=new T.Group();this.scene.add(this.content);
   this.renderer.domElement.addEventListener('click',e=>this.pickAt(e));
   this.resizeObserver=typeof ResizeObserver==='undefined'?null:new ResizeObserver(()=>this.resize());this.resizeObserver?.observe(container);this.resize();
  }
  resize(){const w=this.container.clientWidth||600,h=this.container.clientHeight||400;this.renderer.setSize(w,h,false);this.camera.aspect=w/h;this.camera.updateProjectionMatrix();this.draw();}
  draw(){if(this.renderer&&this.camera)this.renderer.render(this.scene,this.camera);}
  clear(){this.content.traverse(o=>{o.geometry?.dispose();if(o.material){for(const m of Array.isArray(o.material)?o.material:[o.material])m.dispose();}});this.content.clear();this.pick=[];}
  reset(){const c=this.design.candidate.exterior,span=Math.max(c.length,c.width,c.height);this.camera.position.set(c.length/2+span*1.3,span*1.15,c.width/2+span*1.6);this.controls.target.set(c.length/2,c.height/2,c.width/2);this.camera.near=span/1000;this.camera.far=span*20;this.camera.updateProjectionMatrix();this.controls.update();this.draw();}
  box(origin,size,color,options={}){
   const T=this.T,[x,y,z]=origin,[l,w,h]=size;
   const material=new T.MeshLambertMaterial({color,transparent:!!options.opacity,opacity:options.opacity||1,depthWrite:!options.opacity});
   const mesh=new T.Mesh(new T.BoxGeometry(l,h,w),material);mesh.position.set(x+l/2,z+h/2,y+w/2);this.content.add(mesh);
   const edge=new T.LineSegments(new T.EdgesGeometry(mesh.geometry),new T.LineBasicMaterial({color:options.edge||0x172421,transparent:!!options.opacity,opacity:options.opacity||1}));edge.position.copy(mesh.position);this.content.add(edge);
   if(options.package){mesh.userData.package=options.package;this.pick.push(mesh);}
  }
  update(design,scenario,mode,time,packages){
   this.design=design;this.scenario=scenario;this.mode=mode;this.time=time;this.clear();
   const c=design.candidate,{length:L,width:W,height:H}=c.exterior,b=c.body_mm/10,d=c.divider_mm/10,x=c.door1_mm/10+design.interiors_cm[0].length;
   // Aristas exteriores y divisor translúcido; sin techo ni paredes opacas que oculten la carga.
   const frame=new this.T.LineSegments(new this.T.EdgesGeometry(new this.T.BoxGeometry(L,H,W)),new this.T.LineBasicMaterial({color:0x9aa9a2}));frame.position.set(L/2,H/2,W/2);this.content.add(frame);
   // Separación solo visual para que no se superpongan caras coplanares.
   this.box([0,0,0],[L,W,Math.max(.001,b-.08)],'#3d5551');
   this.box([x,b,b],[Math.max(d,.2),design.interiors_cm[0].width,Math.min(design.interiors_cm[0].height,design.interiors_cm[1].height)],'#d3dfdd',{opacity:.3});
   for(const door of doorsAt(design,time)){
    const depth=(door===1?c.door1_mm:c.door2_mm)/10,space=design.interiors_cm[door-1];
    this.box([door===1?0:L-depth,b,b],[depth,space.width,space.height],'#f0a45d',
             {opacity:.30,edge:0xf0a45d});
   }
   for(const p of design.coolant_reservations||[])this.box(geometry(design,p),p.size_cm,'#779db6',{edge:0x203d51});
   for(const p of packages){const delivered=deliveryAt(design,p.id);if(delivered!==null&&delivered<=time)continue;this.box(geometry(design,p),p.size_cm,describe(design,scenario,p,mode,time).color,{package:p});}
   this.draw();
  }
  pickAt(event){const T=this.T,rect=this.renderer.domElement.getBoundingClientRect();const ray=new T.Raycaster();ray.setFromCamera(new T.Vector2((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1),this.camera);const hit=ray.intersectObjects(this.pick)[0];if(hit)this.onSelect(hit.object.userData.package.id);}
  dispose(){this.resizeObserver?.disconnect();this.controls.dispose();this.clear();this.renderer.dispose();this.container.replaceChildren();}
 }
 const api={Viewer,sampleAt,deliveryAt,describe,legend,geometry,clockValue,doorsAt};
 if(typeof module!=='undefined'&&module.exports)module.exports=api;
 root.FrioViewer3D=api;
})(typeof window!=='undefined'?window:globalThis);
