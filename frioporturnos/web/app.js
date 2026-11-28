/* Interfaz offline. Todas las cifras y coordenadas proceden del JSON descargable. */
'use strict';
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = (v,d=2) => v == null ? 'Sin válidos' : Number(v).toLocaleString('es-MX',{minimumFractionDigits:d,maximumFractionDigits:d});
const hour = t => t.slice(11,19);
const stamp = t => Date.parse(t.endsWith('Z') ? t : t+'Z'); // eje de horas locales, independiente de zona del navegador
const palette=['#5ebcca','#edae60','#9a9bdd','#81bf89','#dd8d9c','#c4a568'];
let options, view, run, runs=[], design, selection='0', busy=false, jobId=null;

async function api(path, body) {
  const response=await fetch(path, body===undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const result=await response.json();
  if(!response.ok) throw new Error(result.error || `Error HTTP ${response.status}`);
  return result;
}
function error(message){$('error').textContent=message;$('error').hidden=!message;}
function setBusy(value){busy=value;$('controls').disabled=value;document.querySelectorAll('#saved-buttons button').forEach(b=>b.disabled=value);}
function table(headers,rows){return `<table><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`;}
function setOptions(id, entries, value){$(id).replaceChildren(...entries.map(([key,label])=>new Option(label,key)));if(value!==undefined)$(id).value=String(value);}
function inputContext(){
 const s=options.scenarios.find(s=>s.id===$('scenario').value), c=options.climates.find(c=>c.id===$('climate').value);
 $('input-context').textContent=`${s.locality} · ${s.departure.replace('T',' ')} a ${hour(s.end)} · ${s.package_count} pedidos. ${c.nature==='synthetic'?'Clima SINTÉTICO':'Histórico de reanálisis'}: ${c.source}.`;
}
function scenarioChanged(){
 const s=options.scenarios.find(s=>s.id===$('scenario').value),previous=$('climate').value;
 const cs=options.climates.filter(c=>s.climates.includes(c.id));
 setOptions('climate',cs.map(c=>[c.id,c.label]),cs.some(c=>c.id===previous)?previous:cs[0].id);inputContext();
}
async function openSaved(id){
 if(busy)return;error('');setBusy(true);$('job-status').textContent='Abriendo resultado guardado…';
 try{const data=await api('/api/saved/'+id);showView(data);$('scenario').value=data.scenario_id;scenarioChanged();$('climate').value=data.climate_id;inputContext();
   $('seed').value=data.default_seed;$('population').value=run.parameters.population_size;$('budget').value=run.parameters.budget;
   $('job-status').textContent='Resultado guardado abierto. Ejecutar iniciará una búsqueda nueva con los campos seleccionados.';
 }catch(e){error(e.message);}finally{setBusy(false);}
}
async function execute(action){
 if(busy||!$('run-form').reportValidity())return;error('');setBusy(true);
 $('job-status').textContent='Iniciando una nueva ejecución…';
 try{
   const request={scenario:$('scenario').value,climate:$('climate').value,seed:Number($('seed').value),population:Number($('population').value),budget:Number($('budget').value),action};
   const job=await api('/api/jobs',request);jobId=job.id;poll();
 }catch(e){error(e.message);$('job-status').textContent='No se inició la corrida. Corrige los parámetros y vuelve a intentar.';setBusy(false);}
}
async function poll(){
 try{
   const job=await api('/api/jobs/'+jobId);
   $('job-status').textContent=`${job.message} · ${num(job.elapsed_seconds,1)} s. El resultado anterior permanece disponible mientras termina.`;
   if(job.state==='running'){setTimeout(poll,350);return;}
   if(job.state==='error')throw new Error(job.message);
   const data=await api('/api/jobs/'+jobId+'/result');showView(data);
   $('job-status').textContent=`${job.message} · ${num(job.elapsed_seconds,2)} s · resultado NUEVO. Descarga el JSON para conservarlo.`;
   setBusy(false);
 }catch(e){error(e.message);$('job-status').textContent='Error de ejecución o de conexión. El resultado anterior no fue reemplazado.';setBusy(false);}
}
function showView(data){
 view=data;runs=data.report.runs||[data.report];
 let index=runs.findIndex(r=>r.method===data.default_method&&r.parameters.seed===data.default_seed);if(index<0)index=0;
 $('origin').textContent=data.origin==='saved'?'RESULTADO GUARDADO · NO ES UNA CORRIDA NUEVA':'NUEVA EJECUCIÓN · PARÁMETROS SELECCIONADOS';
 $('view-title').textContent=data.label;
 const meta=runs[0].climate_profile,s=data.scenario;
 $('view-context').textContent=`${s.locality} · ${s.departure.replace('T',' ')}–${hour(s.end)} · ${meta.nature==='synthetic'?'Clima SINTÉTICO':'Clima histórico ERA5'} · ${meta.source}. Modelo y costos académicos.${data.elapsed_seconds!=null?' Duración: '+num(data.elapsed_seconds,2)+' s.':''}`;
 $('download').setAttribute('aria-disabled','false');
 setOptions('run-selector',runs.map((r,i)=>[i,`${r.method==='genetic'?'AG':'Aleatoria'} · semilla ${r.parameters.seed} · ${r.evaluations_performed} evaluaciones`]),index);
 renderComparison();selectRun();updateDownload();
}
function renderComparison(){
 const comparison=!!view.report.runs;$('comparison-section').hidden=!comparison;$('common-history-section').hidden=!comparison;
 if(!comparison)return;
 const summary=view.report.summary;
 $('comparison-table').innerHTML=table(['Semilla','Método','Mejor aptitud','Evaluaciones','Válidos distintos'],summary.map(r=>[esc(r.seed),r.method==='genetic'?'AG':'Aleatoria',num(r.best_fitness,6),esc(r.evaluations),esc(r.distinct_valid_designs)]));
 const winners=[];
 for(const seed of view.report.seeds){const rows=summary.filter(r=>r.seed===seed),a=rows.find(r=>r.method==='genetic')?.best_fitness,b=rows.find(r=>r.method==='random')?.best_fitness;
  winners.push(`Semilla ${seed}: ${a==null&&b==null?'sin soluciones':a==null?'gana aleatoria':b==null?'gana AG':a===b?'empate':a>b?'gana AG':'gana aleatoria'}`);}
 $('comparison-message').textContent=winners.join(' · ')+'. Cada método usa el mismo presupuesto, escenario, pesos y referencias.';
}
function selectRun(){
 run=runs[Number($('run-selector').value)];selection='0';
 $('run-summary').textContent=`${run.evaluations_performed} evaluaciones · ${run.valid_evaluations} válidas · ${run.distinct_valid_designs} diseños válidos distintos · ${run.message}.`;
 const f=run.fitness_settings;
 $('fitness-description').textContent=`Aptitud = ${f.completeness_weight} × completitud/100 − ${f.cost_weight} × costo/${f.cost_reference_mxn} MXN − ${f.mass_weight} × masa/${f.mass_reference_kg} kg. Modelo académico; mayor aptitud es mejor.`;
 $('finalists').innerHTML=table(['Diseño','Aptitud','Costo MXN','Masa total al salir kg','Completitud ponderada','Entregables / solicitados','% de paquetes'],run.finalists.map((f,i)=>{const e=f.evaluation;return [
   `<button type="button" data-finalist="${i}">Finalista ${f.rank}</button>`,num(f.fitness,6),num(e.accounting.cost_mxn),num(e.loaded_mass_kg,3),num(e.thermal_weighted_completeness_pct)+' %',`${e.completed_count} / ${e.requested_count}`,num(100*e.completed_count/e.requested_count)+' %'];}));
 document.querySelectorAll('[data-finalist]').forEach(button=>button.addEventListener('click',()=>{$('design-selector').value=button.dataset.finalist;selectDesign();}));
 $('no-solutions').hidden=run.finalists.length>0;$('no-solutions').textContent='La búsqueda terminó sin diseños válidos. Es un resultado de la corrida, no un error. '+run.message;
 const entries=run.finalists.map((f,i)=>[i,`Finalista ${f.rank} · válido`]);if(view.reference)entries.push(['reference','Diseño inicial · '+(view.reference.design_valid?'válido':'inválido')]);
 setOptions('design-selector',entries,run.finalists.length?0:'reference');$('detail-section').hidden=!entries.length;
 renderReference();renderHistory();renderCommonHistory();if(entries.length)selectDesign();
}
function renderReference(){
 const reference=view.reference;$('reference-section').hidden=!reference;if(!reference)return;
 const best=run.finalists[0]?.evaluation;
 const row=(name,e)=>[esc(name),`<span class="badge ${e.design_valid?'good':'bad'}">${e.design_valid?'Válido':'Inválido'}</span>`,num(e.accounting.cost_mxn),num(e.loaded_mass_kg,3),num(e.thermal_weighted_completeness_pct)+' %',`${e.completed_count}/${e.requested_count}`,esc(e.package_results.filter(p=>p.first_violation).map(p=>`${p.id}: ${p.first_violation.reason} a las ${hour(p.first_violation.time)}`).join('; ')||'Sin desviaciones térmicas')];
 $('reference-summary').innerHTML=table(['Diseño','Estado','Costo MXN','Masa kg','Completitud','Entregables','Primera desviación'],[row('Inicial',reference),...(best?[row('Mejor encontrado',best)]:[])]);
}
function selectDesign(){
 selection=$('design-selector').value;design=selection==='reference'?view.reference:run.finalists[Number(selection)]?.evaluation;if(!design)return;
 const e=design,c=e.candidate;
 $('metrics').innerHTML=[['Validez del diseño',e.design_valid?'Válido':'Inválido'],['Completitud ponderada',num(e.thermal_weighted_completeness_pct)+' %'],['Paquetes entregables',`${e.completed_count} / ${e.requested_count} (${num(100*e.completed_count/e.requested_count)} %)`],['Masa total al salir',num(e.loaded_mass_kg,3)+' kg']].map(([label,value])=>`<div class="metric"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join('');
 $('design-description').innerHTML=`<div class="config-grid"><p><strong>Exterior L × W × H:</strong> ${[c.exterior.length,c.exterior.width,c.exterior.height].map(v=>num(v,3)).join(' × ')} cm</p><p><strong>Costo académico:</strong> ${num(e.accounting.cost_mxn)} MXN</p><p><strong>Materiales cuerpo / puerta 1 / puerta 2:</strong> ${[c.body_material,c.door1_material,c.door2_material].map(esc).join(' / ')}</p><p><strong>Espesores cuerpo / puertas / divisor:</strong> ${[c.body_mm,c.door1_mm,c.door2_mm,c.divider_mm].map(v=>num(v,3)).join(' / ')} mm</p><p><strong>Divisor:</strong> ${num(c.divider_fraction,6)} (${num(100*c.divider_fraction)} % del largo útil para C1)</p><p><strong>Refrigerante C1 / C2:</strong> ${c.coolant.map(r=>num(r.mass_kg,4)).join(' / ')} kg</p></div><p class="muted">Cobertura preliminar: ${num(e.preliminary_weighted_coverage_pct)} %. Masa de paquetes: ${num(e.loaded.reduce((s,p)=>s+p.mass_kg,0),3)} kg; la masa total incluye contenedor y refrigerante. ${esc(selection==='reference'?view.reference_note:'Dimensiones sin redondeo ni reparación posterior disponibles en el JSON.')}</p>`;
 const bases=[...new Set(e.loaded.map(p=>p.origin_cm[2]))].sort((a,b)=>a-b);
 setOptions('layer-selector',[['all','Todas las bases Z'],...bases.map((z,i)=>[i,`Base Z = ${num(z,3)} cm`])],'all');
 setOptions('package-selector',e.loaded.map(p=>[p.id,`${p.id} · compartimento ${p.compartment}`]));
 $('pending').innerHTML=e.pending.length?table(['Pedido','Prioridad','Motivo'],e.pending.map(p=>[esc(p.id),esc(p.priority),esc(p.reason)])):'<p>Sin pedidos pendientes.</p>';
 $('coolant').innerHTML=table(['Compartimento','Energía inicial J','Consumida J','Remanente J','Agotamiento'],e.coolant_energy.map(r=>[esc(r.compartment),num(r.initial_j),num(r.consumed_j),num(r.remaining_j),esc(r.exhausted_at?hour(r.exhausted_at):'No agotado')]));
 renderLayout();renderThermal();
 document.querySelectorAll('#finalists tbody tr').forEach((row,i)=>row.classList.toggle('selected',String(i)===selection));
}
const NS='http://www.w3.org/2000/svg';
function svgNode(tag,attrs={},text){const n=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n;}
function svgRoot(target,box,title){const svg=svgNode('svg',{viewBox:box,role:'img','aria-label':title});svg.append(svgNode('title',{},title));$(target).replaceChildren(svg);return svg;}
function renderLayout(){
 const e=design,c=e.candidate,L=c.exterior.length,W=c.exterior.width,b=c.body_mm/10,d=c.divider_mm/10,t1=c.door1_mm/10,t2=c.door2_mm/10;
 const s=e.interiors_cm,x1=t1,xd=x1+s[0].length,x2=xd+d;
 const svg=svgRoot('layout',`-12 -17 ${L+24} ${W+40}`,'Vista superior a escala del contenedor; X largo, Y ancho; coordenadas en centímetros');
 svg.append(svgNode('rect',{x:0,y:0,width:L,height:W,fill:'#d5e2e7',stroke:'#274d5a','stroke-width':0.6}));
 [[x1,s[0]],[x2,s[1]]].forEach(([x,s],i)=>{
  svg.append(svgNode('rect',{x,y:b,width:s.length,height:s.width,fill:'#f5fcfc',stroke:'#9cb6be','stroke-width':.4}));
  svg.append(svgNode('text',{x:x+s.length/2,y:-6,'text-anchor':'middle',class:'layout-label'},`C${i+1} · ${num(s.length,2)} × ${num(s.width,2)} cm`));
 });
 svg.append(svgNode('rect',{x:xd,y:b,width:d,height:s[0].width,fill:'#547581'}));
 [[0,t1,'Puerta 1'],[L-t2,t2,'Puerta 2']].forEach(([x,width,label])=>{
  svg.append(svgNode('rect',{x,y:b,width,height:s[0].width,fill:'#46a7a0'}));
  svg.append(svgNode('text',{x:x+width/2,y:W+9,'text-anchor':'middle',class:'layout-label'},label));
 });
 for(const p of e.coolant_reservations){const x=(p.compartment===1?x1:x2)+p.origin_cm[0],y=b+p.origin_cm[1];
  svg.append(svgNode('rect',{x,y,width:p.size_cm[0],height:p.size_cm[1],fill:'#bde5f3','fill-opacity':.6,stroke:'#6dabc4','stroke-dasharray':'2 1','stroke-width':.3}));}
 const bases=[...new Set(e.loaded.map(p=>p.origin_cm[2]))].sort((a,b)=>a-b), layer=$('layer-selector').value;
 const packages=e.loaded.filter(p=>layer==='all'||p.origin_cm[2]===bases[Number(layer)]).sort((a,b)=>a.origin_cm[2]-b.origin_cm[2]);
 for(const p of packages){const index=e.loaded.findIndex(item=>item.id===p.id),x=(p.compartment===1?x1:x2)+p.origin_cm[0],y=b+p.origin_cm[1];
   const rect=svgNode('rect',{x,y,width:p.size_cm[0],height:p.size_cm[1],fill:palette[index%palette.length],'fill-opacity':.72,stroke:'#274b58','stroke-width':.5});
   rect.append(svgNode('title',{},`${p.id} · C${p.compartment} · origen ${p.origin_cm.map(v=>num(v,3)).join(', ')} cm · tamaño ${p.size_cm.map(v=>num(v,3)).join(' × ')} cm`));svg.append(rect);
   svg.append(svgNode('text',{x:x+1,y:y+4,class:'layout-id'},p.id));svg.append(svgNode('text',{x:x+1,y:y+8,class:'layout-id'},`Z ${num(p.origin_cm[2],2)}`));
 }
 svg.append(svgNode('text',{x:L/2,y:W+18,'text-anchor':'middle',class:'layout-label'},`Largo exterior ${num(L,2)} cm · ancho ${num(W,2)} cm · X →, Y ↓`));
 $('layout-caption').textContent=`${packages.length} de ${e.loaded.length} paquetes visibles. Azul claro: refrigerante. En vista de todas las bases, las proyecciones pueden superponerse; usa el selector de altura y la tabla para distinguirlas.`;
 $('placements').innerHTML=table(['Pedido','C','Origen X, Y, Z (cm)','Dimensiones orientadas L, W, H (cm)'],e.loaded.map(p=>[esc(p.id),esc(p.compartment),p.origin_cm.map(v=>num(v,3)).join(', '),p.size_cm.map(v=>num(v,3)).join(', ')]));
 updateDownload();
}
/* Gráficas SVG locales; null rompe las líneas y no se interpreta como cero. */
function chart(target,curves,{xLabel='Evaluaciones',yLabel='Aptitud',timeAxis=false,horizontal=[],vertical=[],points=[]}={}){
 const svg=svgRoot(target,'0 0 860 300',`${yLabel} por ${xLabel}`),pad={l:68,r:25,t:25,b:52},width=767,height=223;
 const values=curves.flatMap(c=>c.values.filter(p=>p.y!=null&&Number.isFinite(p.y)));
 const xs=values.map(p=>p.x).concat(vertical.map(v=>v.x)),ys=values.map(p=>p.y).concat(horizontal.map(v=>v.y));
 if(!xs.length||!ys.length){svg.append(svgNode('text',{x:100,y:120,class:'chart-title'},'Sin valores válidos para graficar'));return;}
 let xmin=Math.min(...xs),xmax=Math.max(...xs),ymin=Math.min(...ys),ymax=Math.max(...ys);if(xmin===xmax)xmax=xmin+1;
 const margin=Math.max(.01,(ymax-ymin)*.14);ymin-=margin;ymax+=margin;
 const X=x=>pad.l+(x-xmin)/(xmax-xmin)*width,Y=y=>pad.t+height-(y-ymin)/(ymax-ymin)*height;
 for(let i=0;i<=4;i++){const y=ymin+(ymax-ymin)*i/4,x=xmin+(xmax-xmin)*i/4;
  svg.append(svgNode('line',{x1:pad.l,x2:pad.l+width,y1:Y(y),y2:Y(y),class:'chart-grid'}));
  svg.append(svgNode('text',{x:pad.l-10,y:Y(y)+4,'text-anchor':'end',class:'chart-text'},num(y,2)));
  const label=timeAxis?new Date(x).toISOString().slice(11,16):num(x,0);
  svg.append(svgNode('text',{x:X(x),y:height+pad.t+22,'text-anchor':'middle',class:'chart-text'},label));
 }
 for(const h of horizontal){svg.append(svgNode('line',{x1:pad.l,x2:pad.l+width,y1:Y(h.y),y2:Y(h.y),stroke:h.color||'#b65350','stroke-width':1.5,'stroke-dasharray':'6 4'}));svg.lastChild.append(svgNode('title',{},`Límite ${h.y} °C`));}
 for(const v of vertical){svg.append(svgNode('line',{x1:X(v.x),x2:X(v.x),y1:pad.t,y2:pad.t+height,stroke:v.color,'stroke-width':1.5,'stroke-dasharray':'3 3'}));
   const title=svgNode('title',{},v.label);svg.lastChild.append(title);}
 for(const c of curves){let segment=[];const flush=()=>{if(segment.length){const poly=svgNode('polyline',{points:segment.join(' '),fill:'none',stroke:c.color,'stroke-width':2.4});poly.append(svgNode('title',{},c.label));svg.append(poly);segment=[];}};
  for(const p of c.values){if(p.y==null){flush();continue;}segment.push(`${X(p.x)},${Y(p.y)}`);}flush();
  for(const p of c.values.filter(p=>p.y!=null)){const dot=svgNode('circle',{cx:X(p.x),cy:Y(p.y),r:c.values.length>60?1:2.8,fill:c.color});dot.append(svgNode('title',{},`${c.label}: ${num(p.y,4)} · ${timeAxis?new Date(p.x).toISOString().slice(11,19):p.x}`));svg.append(dot);}
 }
 for(const p of points){const x=X(p.x),y=Y(p.y);svg.append(svgNode('path',{d:`M ${x-5} ${y-5} L ${x+5} ${y+5} M ${x+5} ${y-5} L ${x-5} ${y+5}`,stroke:'#bf3737','stroke-width':2}));}
 svg.append(svgNode('text',{x:20,y:15,class:'chart-title'},yLabel));svg.append(svgNode('text',{x:pad.l+width/2,y:290,'text-anchor':'middle',class:'chart-text'},xLabel));
}
function renderThermal(){
 const id=$('package-selector').value,p=design.package_results.find(p=>p.id===id),definition=view.scenario.packages.find(p=>p.id===id);
 if(!p||!definition){$('thermal-chart').replaceChildren();$('thermal-note').textContent='No hay paquetes cargados para graficar.';updateDownload();return;}
 const rows=design.temperature_series[id].filter(row=>row.time<=p.delivery_time),violation=p.first_violation;
 const events=design.events.filter(e=>e.type==='opening'&&e.compartment===p.compartment&&e.time<=p.delivery_time);
 $('thermal-note').textContent=`${id} · C${p.compartment} · rango [${definition.min_c}, ${definition.max_c}] °C · entrega ${hour(p.delivery_time)}. Aperturas: ${events.map(e=>hour(e.time)+' ('+e.duration_seconds+' s)').join(', ')||'ninguna'}. ${violation?`Primera desviación por ${violation.reason}: ${hour(violation.time)}; detectada a ${hour(violation.detected_at)} con ${num(violation.temperature_c,3)} °C.`:'Conserva ambos límites desde la salida hasta la entrega.'}`;
 chart('thermal-chart',[{label:id,color:'#1689b6',values:rows.map(row=>({x:stamp(row.time),y:row.temperature_c}))}],{
  xLabel:'Hora local · '+p.delivery_time.slice(0,10),yLabel:'Temperatura °C',timeAxis:true,
  horizontal:[{y:definition.min_c},{y:definition.max_c}],
  vertical:[...events.map(e=>({x:stamp(e.time),color:'#d99929',label:`Apertura C${e.compartment} ${hour(e.time)} · ${e.duration_seconds} s`})),{x:stamp(p.delivery_time),color:'#147b5b',label:'Entrega '+hour(p.delivery_time)}],
  points:violation?[{x:stamp(violation.time),y:violation.time_method==='linear_step_crossing'?(violation.reason==='calor'?definition.max_c:definition.min_c):violation.temperature_c}]:[]});updateDownload();
}
function renderHistory(){
 $('history-title').textContent=run.method==='genetic'?'Evolución del AG · población por generación':'Búsqueda aleatoria · lotes de evaluaciones';
 chart('history-chart',[{label:'Mejor válido',color:'#1689b6',values:run.history.map(h=>({x:h.generation,y:h.best_valid_fitness}))},{label:'Promedio válido',color:'#8870be',values:run.history.map(h=>({x:h.generation,y:h.mean_valid_fitness}))}],{xLabel:run.method==='genetic'?'Generación':'Lote'});
 $('history-table').innerHTML=table(['Generación / lote','Válidos / población','Mejor válido','Promedio válido','Evaluaciones acumuladas'],run.history.map(h=>[esc(h.generation),`${h.valid_count} / ${h.population_count}`,num(h.best_valid_fitness,6),num(h.mean_valid_fitness,6),esc(h.evaluations_so_far)]));
}
function renderCommonHistory(){
 if(!view.report.runs)return;
 const pair=runs.filter(r=>r.parameters.seed===run.parameters.seed);
 chart('common-history',pair.map(r=>({label:r.method==='genetic'?'AG':'Aleatoria',color:r.method==='genetic'?'#1689b6':'#c27930',values:r.history.map(h=>({x:h.evaluations_so_far,y:h.best_so_far}))})),{xLabel:`Evaluaciones acumuladas · semilla ${run.parameters.seed}`});
}
function updateDownload(){
 if(!view?.download_url)return;
 const query=new URLSearchParams({run_index:$('run-selector').value,design:selection,package_id:$('package-selector').value,base_z_layer:$('layer-selector').value});
 $('download').href=view.download_url+'?'+query;
 $('download').download=`frioporturnos-${view.origin==='saved'?'guardado':'nuevo'}-${view.scenario_id}.json`;
}
async function init(){try{
 options=await api('/api/options');setOptions('scenario',options.scenarios.map(s=>[s.id,s.label]),'demo');scenarioChanged();
 for(const saved of options.saved){const b=document.createElement('button');b.type='button';b.textContent=saved.label;b.addEventListener('click',()=>openSaved(saved.id));$('saved-buttons').append(b);}
 $('scenario').addEventListener('change',scenarioChanged);$('climate').addEventListener('change',inputContext);
 $('run-form').addEventListener('submit',e=>{e.preventDefault();execute('genetic');});$('compare-button').addEventListener('click',()=>execute('compare'));
 $('run-selector').addEventListener('change',selectRun);$('design-selector').addEventListener('change',selectDesign);
 $('layer-selector').addEventListener('change',renderLayout);$('package-selector').addEventListener('change',renderThermal);
 await openSaved('initial');
 }catch(e){error(e.message);}}
init();
