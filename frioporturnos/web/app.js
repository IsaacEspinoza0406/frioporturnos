/* Interfaz offline. Todas las cifras y coordenadas proceden del JSON descargable. */
'use strict';
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = (v,d=2) => v == null ? 'Sin válidos' : Number(v).toLocaleString('es-MX',{minimumFractionDigits:d,maximumFractionDigits:d});
const hour = t => t.slice(11,19);
const stamp = t => Date.parse(/(?:Z|[+-]\d{2}:\d{2})$/.test(t) ? t : t+'Z'); // admite UTC explícito y horas locales legacy
const climateMeta = () => view?.inputs?.climate_profile || design?.climate_profile || run?.finalists?.[0]?.evaluation?.climate_profile || {};
function climateLocalParts(t,zone=climateMeta().timezone){
 if(!t)return '';
 const date=new Date(stamp(t));
 if(!zone)return t.replace('T',' ');
 const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(date).map(p=>[p.type,p.value]));
 return `${parts.year}-${parts.month}-${parts.day} ${parts.hour}:${parts.minute}:${parts.second}`;
}
function climateClock(t,meta=climateMeta()){
 return meta.time_basis==='utc'?climateLocalParts(t,meta.timezone).slice(11,19):hour(t);
}
function climateDate(t,meta=climateMeta()){
 return meta.time_basis==='utc'?climateLocalParts(t,meta.timezone).slice(0,10):t.slice(0,10);
}
function localDateFromUtc(t,zone){return climateLocalParts(t,zone).slice(0,16).replace(' ','T');}
let layoutViewer=null, viewerStart=0, viewerTime=0;
let options, view, run, runs=[], design, selection='0', busy=false, jobId=null;
let panel='editor', jobOrigin='preset', customReady=false, climateStudy=null;
let jobPanel, cancelling=false;

async function api(path, body) {
  const response=await fetch(path, body===undefined ? {} : {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const result=await response.json();
  if(!response.ok){
    const problem=new Error(result.error || `Error HTTP ${response.status}`);
    problem.field=result.field;
    throw problem;
  }
  return result;
}
function error(message){$('error').textContent=message;$('error').hidden=!message;}
function setBusy(value){
 busy=value;$('controls').disabled=value;$('custom-controls').disabled=value||!customReady;$('repeat-controls').disabled=value;
 document.querySelectorAll('#saved-buttons button').forEach(b=>b.disabled=value);
 $('show-base-climate').disabled=value;$('show-repeat-climate').disabled=value;
 $('scenario-load').disabled=value||!customReady;
}
function setPanel(name, focus=false){
 const editorSections={editor:'route-section',packages:'packages-section',vehicle:'vehicle-section',execute:'execute-section'};
 const isEditor=Object.hasOwn(editorSections,name);
 panel=name;
 $('editor-panel').hidden=!isEditor;
 $('results-panel').hidden=name!=='results';
 $('catalog-panel').hidden=name!=='catalog';
 for(const [key,id] of Object.entries(editorSections)) $(id).hidden=key!==name;
 $('preset-section').hidden=name!=='execute';
 document.querySelector('.editor-submit').hidden=name!=='execute';
 for(const key of [...Object.keys(editorSections),'results','catalog']) $('nav-'+key).setAttribute('aria-pressed',String(key===name));
 if(focus){
  const title=$(isEditor?({editor:'route-title',packages:'packages-title',vehicle:'capacity-title',execute:'optimization-title'}[name]):name==='results'?'view-title':'catalog-title');
  title.tabIndex=-1; title.focus({preventScroll:true}); window.scrollTo(0,0);
 }
}
window.addEventListener('editor-reveal-field',event=>{
 const section=event.detail?.closest('.editor-step');
 const name=({'route-section':'editor','packages-section':'packages','vehicle-section':'vehicle','execute-section':'execute'})[section?.id];
 if(name)setPanel(name);
});

function jobStatus(message, origin=jobOrigin){
 $('job-status').textContent=message;
 if(origin==='custom') $('editor-status').textContent=message;
}
function repeatError(message){
 $('repeat-error').textContent=message||'';
 $('repeat-error').hidden=!message;
}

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
function initPreparedScenarios(){
 const entries=options.prepared_scenarios||[];
 const pairs=[...new Set(entries.map(item=>item.pair))];
 setOptions('scenario-pair',pairs.map(pair=>[pair,pair]));
 function choiceChanged(){
  const item=entries.find(entry=>entry.id===$('scenario-choice').value);
  const target=$('scenario-description');target.replaceChildren();
  if(!item){$('scenario-load').disabled=true;return;}
  for(const [prefix,text] of [['Objetivo: ',item.objective],['Qué cambia: ',item.change],['Observa: ',item.observe]]){
   const p=document.createElement('p');p.textContent=prefix+text;target.append(p);
  }
  const climate=options.custom_climates.find(c=>c.id===item.request.climate);
  if(!climate?.downloaded){
   const notice=document.createElement('p');notice.textContent='Perfil climático no disponible en este equipo. Puedes cargar el ejemplo, pero no ejecutarlo hasta preparar el perfil local.';target.append(notice);
  }
  $('scenario-load').disabled=!customReady||busy;
 }
 function pairChanged(){
  const items=entries.filter(item=>item.pair===$('scenario-pair').value);
  setOptions('scenario-choice',items.map(item=>[item.id,item.title]));
  choiceChanged();
 }
 $('scenario-pair').addEventListener('change',pairChanged);
 $('scenario-choice').addEventListener('change',choiceChanged);
 $('scenario-load').addEventListener('click',()=>{
  if(busy||!customReady)return;
  const item=entries.find(entry=>entry.id===$('scenario-choice').value);
  if(item&&roundEditor.loadScenario(item))setPanel('editor',true);
 });
 pairChanged();
}
async function openSaved(id, navigate=true){
 if(busy)return;
 error('');setBusy(true);jobStatus('Abriendo resultado guardado…','preset');
 try{
   const data=await api('/api/saved/'+id);
   showView(data);
   $('scenario').value=data.scenario_id;scenarioChanged();$('climate').value=data.climate_id;inputContext();
   $('seed').value=data.default_seed;$('population').value=run.parameters.population_size;$('budget').value=run.parameters.budget;
   if($('algorithm-variant')) $('algorithm-variant').value=run.parameters.algorithm_variant||'classic';
   if($('packing-policy')) $('packing-policy').value=run.parameters.packing_policy||'preference_genes';
   if($('capacity-model')) $('capacity-model').value=run.parameters.capacity_model||'fixed';
   jobStatus('Resultado guardado abierto. Ejecutar iniciará una búsqueda nueva con los campos seleccionados.','preset');
   if(navigate) setPanel('results',true);
 }catch(e){error(e.message);}finally{setBusy(false);}
}
function execute(action){
 if(busy||!$('run-form').reportValidity())return;
 return startJob({scenario:$('scenario').value,climate:$('climate').value,seed:Number($('seed').value),
   population:Number($('population').value),budget:Number($('budget').value),
   algorithm_variant:$('algorithm-variant')?.value||'classic',
   packing_policy:$('packing-policy')?.value||'preference_genes',
   capacity_model:$('capacity-model')?.value||'fixed',action},'preset');
}
function monitorError(message=''){
 $('job-monitor-error').textContent=message;
 $('job-monitor-error').hidden=!message;
}
function updateMonitor(message, job=null){
 $('job-monitor').hidden=false;
 if($('job-phase').textContent!==message) $('job-phase').textContent=message;
 const total=job?.evaluations_total;
 const meter=$('job-progress');
 if(Number.isInteger(total)&&total>0){
  meter.max=total;meter.value=job.evaluations_done;
  $('job-progress-count').textContent=`${job.evaluations_done} de ${total} evaluaciones`;
 }else{
  meter.removeAttribute('value');$('job-progress-count').textContent='';
 }
}
function finishMonitor(message, {result=false, hide=false}={}){
 const cancelFocused=document.activeElement===$('cancel-job');
 jobId=null;cancelling=false;
 $('cancel-job').hidden=true;$('job-meter').hidden=true;$('view-new-result').hidden=!result;
 $('dismiss-job').hidden=false;
 updateMonitor(message);
 if(hide) $('job-monitor').hidden=true;
 else if(cancelFocused) $('job-phase').focus({preventScroll:true});
 setBusy(false);
}
function jobError(problem, status){
 error(problem.message);
 if(jobOrigin==='custom') roundEditor.note(problem.message,problem.field);
 if(jobOrigin==='climate') repeatError(problem.message);
 jobStatus(status);
 finishMonitor(status);
 monitorError(problem.message);
}
async function startJob(request, origin){
 if(busy)return;
 jobOrigin=origin;jobPanel=panel;
 error('');repeatError('');setBusy(true);
 $('job-meter').hidden=false;$('dismiss-job').hidden=true;$('view-new-result').hidden=true;
 monitorError();
 if(origin==='custom') $('editor-status').textContent='';
 updateMonitor('Preparando simulación…');
 try{
   const job=await api('/api/jobs',request);jobId=job.id;
   $('cancel-job').hidden=false;$('cancel-job').disabled=false;
   poll(jobId,job);
 }catch(e){
   jobError(e,'No se inició la corrida. Revisa los datos e inténtalo de nuevo.');
 }
}
async function cancelJob(){
 const id=jobId;
 if(!id||cancelling)return;
 cancelling=true;$('cancel-job').disabled=true;monitorError();
 try{
  const job=await api('/api/jobs/'+id+'/cancel',{});
  if(id===jobId&&job.state==='running') updateMonitor('Cancelando al terminar la evaluación en curso…',job);
 }catch(e){
  if(id!==jobId)return;
  cancelling=false;$('cancel-job').disabled=false;
  monitorError('No se pudo solicitar la cancelación. La simulación sigue en seguimiento.');
 }
}
async function poll(id, initial=null){
 try{
   const job=initial||await api('/api/jobs/'+id);
   if(id!==jobId)return;
   if(job.state==='running'){
    const method=job.method==='random'?'Búsqueda aleatoria':'Algoritmo genético';
    const message=job.cancel_requested||cancelling?'Cancelando al terminar la evaluación en curso…':method+' en curso';
    updateMonitor(message,job);
    setTimeout(()=>poll(id),350);return;
   }
   if(job.state==='cancelled'){
    finishMonitor('Simulación cancelada. Se conserva el resultado anterior.');
    monitorError();return;
   }
   if(job.state==='error')throw new Error(job.message);
   updateMonitor('Preparando resultados…',job);
   $('cancel-job').disabled=true;
   const data=await api('/api/jobs/'+id+'/result');
   showView(data);
   const showNow=panel===jobPanel||panel==='results';
   finishMonitor(job.message,{result:!showNow,hide:showNow});
   if(panel===jobPanel&&panel!=='results') setPanel('results',true);
 }catch(e){
   jobError(e,'Error de ejecución o de conexión. El resultado anterior no fue reemplazado.');
 }
}
function climateRows(report){
 return (report.runs||[report]).map(r=>{
   const f=r.finalists[0],v=f?.evaluation;
   return {method:r.method,seed:r.parameters.seed,evaluations:r.evaluations_performed,valid_evaluations:r.valid_evaluations,
     best_fitness:f?.fitness,best_cost_mxn:v?.accounting.cost_mxn,best_mass_kg:v?.loaded_mass_kg,
     best_completeness_pct:v?.thermal_weighted_completeness_pct,best_completed_count:v?.completed_count};
 });
}
function repeatDateLimits(){
 const profile=options?.custom_climates?.find(c=>c.id===$('repeat-climate').value);
 if(!profile)return;
 $('repeat-date').min=localDateFromUtc(profile.period_start,profile.timezone).slice(0,10);
 $('repeat-date').max=localDateFromUtc(profile.period_end,profile.timezone).slice(0,10);
 const day=$('repeat-date').value;
 const hint=$('repeat-date-hint');
 if(hint){
  const covered=day>=$('repeat-date').min&&day<=$('repeat-date').max;
  hint.textContent=covered
   ? `Fecha conservada: ${day}. El perfil seleccionado tiene cobertura para esta fecha.`
   : `La fecha ${day||'original'} se conserva; el perfil seleccionado no tiene cobertura. Elige una fecha disponible para continuar.`;
 }
}
function renderClimateStudy(data, pair){
 const isCustom=data.scenario_id==='custom'&&!!data.job_id;
 $('climate-study').hidden=!isCustom;
 $('climate-pair').hidden=true;
 climateStudy=null;
 if(!isCustom) return;
 const available=(options.custom_climates||[]).filter(c=>c.downloaded);
 setOptions('repeat-climate',available.map(c=>[c.id,c.locality||c.label]),available.some(c=>c.id===data.climate_id)?data.climate_id:available[0]?.id);
 if(!available.length){$('repeat-controls').disabled=true;$('repeat-error').hidden=false;$('repeat-error').textContent='No hay perfiles de capital para comparar en este equipo.';return;}
 repeatDateLimits();
 const date=$('repeat-date');
 // La comparación parte de la misma fecha local. Si el perfil no la cubre,
 // se informa sin sustituirla por otra fecha de manera silenciosa.
 date.value=data.scenario.departure.slice(0,10);
 repeatDateLimits();
 repeatError('');
 const comparison=data.climate_comparison;
 climateStudy=pair||(comparison?{
   base:comparison.base,baseId:comparison.base_job_id,repeatId:data.job_id,
   repeated:{...data.scenario,runs:climateRows(data.report)},
 }:null);
 if(!climateStudy)return;
 const {base,repeated,baseId,repeatId}=climateStudy;
 $('climate-pair').hidden=false;
 const label=s=>`${s.locality} · ${s.departure.replace('T',' ')}`;
 $('climate-pair-context').textContent='Base: '+label(base)+'. Repetida: '+label(repeated)+'.';
 const metric=(n,d=2,unit='')=>n==null?'—':num(n,d)+unit;
 $('climate-pair-table').innerHTML=table(['Corrida','Método','Semilla','Válidas / evaluadas','Aptitud','Costo (MXN)','Masa (kg)','Cumplimiento según prioridad','Pedidos que cumplen'],
   [['Base',base.runs],['Repetida',repeated.runs]].flatMap(([name,values])=>values.map(row=>[
     name,row.method==='genetic'?'AG':'Aleatoria',esc(row.seed),`${row.valid_evaluations} / ${row.evaluations}`,
     metric(row.best_fitness,6),metric(row.best_cost_mxn),metric(row.best_mass_kg),
     metric(row.best_completeness_pct,2,' %'),metric(row.best_completed_count,0),
   ])));
 $('show-base-climate').setAttribute('aria-pressed',String(data.job_id===baseId));
 $('show-repeat-climate').setAttribute('aria-pressed',String(data.job_id===repeatId));
}
async function selectClimateResult(which){
 if(busy||!climateStudy)return;
 const pair=climateStudy;
 const selected=which==='base'?pair.baseId:pair.repeatId;
 if(!selected||view.job_id===selected)return;
 repeatError('');setBusy(true);
 try{showView(await api('/api/jobs/'+encodeURIComponent(selected)+'/result'),pair);}
 catch(e){repeatError(e.message);}
 finally{setBusy(false);}
}
function showView(data,pair=null){
 view=data;runs=data.report.runs||[data.report];
 let index=runs.findIndex(r=>r.method===data.default_method&&r.parameters.seed===data.default_seed);if(index<0)index=0;
 $('origin').textContent=data.origin==='saved'?'Demostración guardada':'Simulación nueva';
 $('view-title').textContent=data.label;
 const provenance=$('saved-provenance'),labels={finalists_reproduced:'finalistas reevaluados',historical_incompatible:'resultado histórico incompatible',unverified:'resultado histórico sin verificar'};provenance.hidden=!data.saved_provenance;provenance.textContent=data.saved_provenance?`Resultado guardado · ${labels[data.saved_provenance.status]||'estado de verificación desconocido'}: ${data.saved_provenance.detail} La búsqueda y la referencia guardadas no se reproducen automáticamente.`:'';
 const meta=data.inputs?.climate_profile||runs[0].climate_profile||runs[0].finalists?.[0]?.evaluation?.climate_profile||{},s=data.scenario;
 $('view-context').textContent=`${s.locality} · ${s.departure.replace('T',' ')} → ${s.end.replace('T',' ')} · ${meta.nature==='synthetic'?'clima sintético':'clima histórico'}. Estimaciones del modelo.`;
 $('run-filter').hidden=runs.length<2;
 $('download').setAttribute('aria-disabled','false');
 setOptions('run-selector',runs.map((r,i)=>[i,`${r.method==='genetic'?'AG':'Aleatoria'} · semilla ${r.parameters.seed} · ${r.evaluations_performed} evaluaciones`]),index);
 renderComparison();selectRun();renderClimateStudy(data,pair);updateDownload();
}
function renderComparison(){
 const comparison=!!view.report.runs;$('comparison-section').hidden=!comparison;$('common-history-section').hidden=!comparison;
 if(!comparison)return;
 const summary=view.report.summary;
 const pareto=view.report.runs.some(r=>r.parameters.algorithm_variant==='nsga2');
 const observed=r=>Object.hasOwn(r,'best_observed_fitness')?r.best_observed_fitness:r.best_fitness;
 $('comparison-table').innerHTML=table(['Semilla','Método',pareto?'Aptitud del primer representante':'Aptitud del primer finalista','Mejor aptitud observada','Evaluaciones','No evaluadas','Válidos distintos'],summary.map(r=>[esc(r.seed),r.method==='genetic'?'AG':'Aleatoria',num(r.best_fitness,6),num(observed(r),6),esc(r.evaluations),r.not_evaluated==null?'—':esc(r.not_evaluated),esc(r.distinct_valid_designs)]));
 const winners=[];
 for(const seed of view.report.seeds){const rows=summary.filter(r=>r.seed===seed),a=observed(rows.find(r=>r.method==='genetic')||{}),b=observed(rows.find(r=>r.method==='random')||{});
  winners.push(`Semilla ${seed}: ${a==null&&b==null?'sin soluciones':a==null?'gana aleatoria':b==null?'gana AG':a===b?'empate':a>b?'gana AG':'gana aleatoria'}`);}
 $('comparison-message').textContent=view.report.runs.some(r=>r.parameters.algorithm_variant==='nsga2') ? 'NSGA-II muestra compromisos entre objetivos; no existe un ganador universal. Ambos métodos usan el mismo presupuesto y escenario.' : winners.join(' · ')+'. Cada método usa el mismo presupuesto, escenario, pesos y referencias.';
}
const diagnosticGroups={
  hot:['Temperatura superior al límite','Revisa la temperatura inicial, los límites y el refrigerante disponible.'],
  cold:['Temperatura inferior al límite','Revisa la temperatura inicial y el rango permitido para esos pedidos.'],
  thermal:['Desviación térmica','Revisa las temperaturas y los límites de los pedidos.'],
  no_loaded_packages:['Ningún pedido cargado','Revisa dimensiones, masa máxima y ventanas de recepción.'],
  physical_design:['Configuración física fuera de los límites','Revisa el espacio de carga, la masa máxima y el refrigerante disponible.'],
  unloading:['Descarga conservadora no verificada','Consulta puerta, parada, pedido y causa en el informe; no prueba imposibilidad física.'],
  integration_not_evaluated:['Integración no evaluada','No se completó el cálculo térmico; no se clasifica la factibilidad física.'],
  other:['Otra restricción','Consulta los detalles del informe descargable.'],
};
function summarizeConstraints(report){
 const counts=new Map();
 for(const row of report.evaluation_log||[]){
  if(row.valid) continue;
  const categories=new Set((row.constraints||[]).map(({type,reason})=>{
   if(type==='thermal_range')return reason==='calor'?'hot':reason==='frio'?'cold':'thermal';
   return ['no_loaded_packages','physical_design','unloading','integration_not_evaluated'].includes(type)?type:'other';
  }));
  for(const category of categories) counts.set(category,(counts.get(category)||0)+1);
 }
 return [...counts].sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]));
}
function renderNoSolutions(report){
 const box=$('no-solutions');
 box.hidden=report.finalists.length>0;
 box.replaceChildren();
 if(box.hidden)return;
 const message=document.createElement('p');
 message.textContent=report.valid_evaluations>0?'No se pudo materializar un finalista verificable; consulta el registro.':
  `No se mostraron finalistas en ${report.evaluations_performed} intentos (${report.not_evaluated??0} no evaluados). Esto no prueba que no exista un diseño viable.`;
 box.append(message);
 const reasons=summarizeConstraints(report);
 if(!reasons.length)return;
 const note=document.createElement('p');
 note.textContent='Restricciones y fallos de integración observados. Un intento puede aparecer en más de una causa.';
 const list=document.createElement('ul');
 for(const [key,count] of reasons){
  const [label,tip]=diagnosticGroups[key];
  const item=document.createElement('li');
  item.textContent=`${label} · ${count} de ${report.evaluations_performed} evaluaciones. ${tip}`;
  list.append(item);
 }
 box.append(note,list);
}
function selectRun(){
 run=runs[Number($('run-selector').value)];selection='0';
 const count=run.finalists_shown??run.finalists.length, missing=run.missing_finalists??3-count;
 const display=count===0?'Sin finalistas':count<3?'Selección parcial':'Selección completa';
 const representative=run.parameters.algorithm_variant==='nsga2'?'Primer representante del frente':'Primer finalista';
 $('run-summary').textContent=`${display}: ${count} de 3. ${missing?`Faltan ${missing}. `:''}${count?`${representative}: ${num(run.finalists[0].fitness,6)}. `:''}${Object.hasOwn(run,'best_observed_fitness')?`Mejor aptitud observada: ${num(run.best_observed_fitness,6)}.`:''}`;
 $('search-diagnostics').textContent=`${run.evaluations_performed} intentos: ${run.valid_evaluations} válidos, ${run.invalid_evaluations} inválidos, ${run.not_evaluated??'—'} no evaluados · ${run.distinct_valid_designs} válidos distintos · ${run.duplicate_genome_evaluations} duplicados. ${run.trace_reevaluations!=null?`Reevaluaciones de trazas (fuera del presupuesto): ${run.trace_reevaluations}. `:''}${view.elapsed_seconds!=null?'Duración: '+num(view.elapsed_seconds,2)+' s.':''}`;
 const f=run.fitness_settings;
 $('fitness-description').textContent=`Aptitud = ${f.completeness_weight} × completitud/100 − ${f.cost_weight} × costo/${f.cost_reference_mxn} MXN − ${f.mass_weight} × masa/${f.mass_reference_kg} kg. Modelo académico; mayor aptitud es mejor.`;
 const p=run.parameters, genes=run.search_space?.real_gene_names||[];
 const variant=p.algorithm_variant==='enhanced'
  ? `variante mejorada (SBX η=${p.sbx_eta}, torneo sin reemplazo, mutación reflexiva adaptativa hasta ${p.min_mutation_scale}, diversidad ${p.diversity_min_distance}, estancamiento ${p.stagnation_generations} gen.)`
  : p.algorithm_variant==='nsga2'
  ? 'variante multiobjetivo NSGA-II (frente de Pareto 3D completitud-costo-masa, orden no dominado y distancia de agolpamiento)'
  : 'variante clásica (Fase 3)';
 const searchDescription=run.method==='genetic'
  ? `Algoritmo genético (${variant}): población ${p.population_size}, presupuesto ${p.budget}, torneo ${p.tournament_size}, cruce ${num(100*p.crossover_probability,0)} %, mutación ${num(100*p.mutation_probability,0)} %, escala ${p.mutation_scale}, élites ${p.elite_count}. Flujo: población inicial → evaluación y restricciones → selección por torneo → cruce → mutación → elitismo → archivo de finalistas. ${p.budget<=p.population_size?'El presupuesto no supera la población inicial: no se evalúan descendientes y no puede observarse evolución por cruce y mutación.':`Historial registrado: ${run.history.length} generaciones; consulta la gráfica inferior.`}`
  : `Búsqueda aleatoria: presupuesto ${p.budget} evaluaciones. Genera y evalúa candidatos aleatorios sin selección por torneo, cruce, mutación ni elitismo. Historial registrado: ${run.history.length} lotes.`;
 $('algorithm-details').textContent=`Entradas fijas: pedidos, ruta, vehículo, catálogo y perfil climático. Representación de cada candidato: ${genes.length} valores reales (9 físicos + ${Math.max(0,genes.length-9)} claves de pedido) y 3 identificadores de material. ${searchDescription}`;
 $('finalists').innerHTML=table(['Diseño','Puntuación','Costo (MXN)','Masa al salir / límite (kg)','Largo × ancho × alto (cm)','Compartimentos con pedidos','Cumplimiento según prioridad','Pedidos que cumplen / total'],run.finalists.map((f,i)=>{const e=f.evaluation;const c=e.candidate;const occupied=[...new Set(e.loaded.map(item=>item.compartment))].sort().map(n=>`C${n}`).join(' y ')||'Ninguno';return [
   `<button type="button" data-finalist="${i}">${i===0&&run.parameters.algorithm_variant!=='nsga2'?'Mejor encontrado':`Finalista ${f.rank}`}</button>`,num(f.fitness,4),num(e.accounting.cost_mxn),`${num(e.loaded_mass_kg,2)} / ${num(view.scenario?.vehicle?.max_loaded_mass_kg,2)}`,`${num(c.exterior.length,1)} × ${num(c.exterior.width,1)} × ${num(c.exterior.height,1)}`,occupied,num(e.thermal_weighted_completeness_pct)+' %',`${e.completed_count} de ${e.requested_count}`];}));
 document.querySelectorAll('[data-finalist]').forEach(button=>button.addEventListener('click',()=>{$('design-selector').value=button.dataset.finalist;selectDesign();}));
 renderNoSolutions(run);
 const entries=run.finalists.map((f,i)=>[i,`Finalista ${f.rank} · válido`]);if(view.reference)entries.push(['reference','Diseño inicial · '+(view.reference.design_valid?'válido':'inválido')]);
 setOptions('design-selector',entries,run.finalists.length?0:'reference');$('detail-section').hidden=!entries.length;
 if(!entries.length){setOptions('package-selector',[]);setOptions('layer-selector',[]);selection='';}

 renderReference();renderHistory();renderCommonHistory();if(entries.length)selectDesign();
}
function renderReference(){
 const reference=view.reference;$('reference-section').hidden=!reference;if(!reference)return;
 const best=run.finalists[0]?.evaluation;
 const row=(name,e)=>[esc(name),`<span class="badge ${e.design_valid?'good':'bad'}">${e.design_valid?'Válido':'Inválido'}</span>`,num(e.accounting.cost_mxn),num(e.loaded_mass_kg,3),num(e.thermal_weighted_completeness_pct)+' %',`${e.completed_count}/${e.requested_count}`,esc(e.package_results.filter(p=>p.first_violation).map(p=>`${p.id}: ${p.first_violation.reason} a las ${climateClock(p.first_violation.time,e.climate_profile)}`).join('; ')||'Sin desviaciones térmicas')];
 $('reference-summary').innerHTML=table(['Diseño','Estado','Costo MXN','Masa kg','Cumplimiento según prioridad','Pedidos que cumplen','Primera desviación'],[row('Inicial',reference),...(best?[row('Mejor encontrado',best)]:[])]);
}
function selectDesign(){
 selection=$('design-selector').value;design=selection==='reference'?view.reference:run.finalists[Number(selection)]?.evaluation;if(!design)return;
 const e=design,c=e.candidate;
 const unload=e.unloading;
 $('unloading-note').textContent=unload?.valid?'Abertura ideal, barrido axial libre y apoyo de la carga restante en cada retiro. Sin reordenar las paradas ni recolocar pedidos.':'Este informe no contiene evidencia de descarga con el criterio actual.';
 $('unloading-sequence').innerHTML=unload?.valid?table(['Orden','Parada','Puerta','Pedido','Paso','Pedidos restantes','Apoyo mínimo (%)'],
  unload.removals.map((x,i)=>[i+1,esc(x.stop_id),'C'+esc(x.door),esc(x.package_id),x.aperture_clear&&x.sweep_clear?'Libre':'No verificado',
   esc(x.support.remaining_count),x.support.min_fraction==null?'—':num(100*x.support.min_fraction,1)])):'';
 $('metrics').innerHTML=[['Estado del diseño',e.design_valid?'Válido':'Inválido'],['Pedidos que cumplen',`${e.completed_count} de ${e.requested_count}`],['Pedidos pendientes',e.pending.length],['Costo estimado',num(e.accounting.cost_mxn)+' MXN'],['Masa al salir',num(e.loaded_mass_kg,2)+' kg']].map(([label,value])=>`<div class="metric"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`).join('');
 $('design-description').innerHTML=`<div class="config-grid"><p><strong>Exterior L × W × H:</strong> ${[c.exterior.length,c.exterior.width,c.exterior.height].map(v=>num(v,3)).join(' × ')} cm</p><p><strong>Costo académico:</strong> ${num(e.accounting.cost_mxn)} MXN</p><p><strong>Materiales cuerpo / puerta 1 / puerta 2:</strong> ${[c.body_material,c.door1_material,c.door2_material].map(esc).join(' / ')}</p><p><strong>Espesores cuerpo / puertas / divisor:</strong> ${[c.body_mm,c.door1_mm,c.door2_mm,c.divider_mm].map(v=>num(v,3)).join(' / ')} mm</p><p><strong>Divisor:</strong> ${num(c.divider_fraction,6)} (${num(100*c.divider_fraction)} % del largo útil para C1)</p><p><strong>Refrigerante C1 / C2:</strong> ${c.coolant.map(r=>num(r.mass_kg,4)).join(' / ')} kg</p></div><p class="muted">Cumplimiento según prioridad: ${num(e.thermal_weighted_completeness_pct)} %. Pedidos que cumplen (porcentaje simple): ${num(100*e.completed_count/e.requested_count)} %. Cobertura preliminar: ${num(e.preliminary_weighted_coverage_pct)} %. Masa de paquetes: ${num(e.loaded.reduce((s,p)=>s+p.mass_kg,0),3)} kg; la masa total incluye contenedor y refrigerante. ${esc(selection==='reference'?view.reference_note:'Dimensiones sin redondeo ni reparación posterior disponibles en el JSON.')}</p>`;
 const bases=[...new Set(e.loaded.map(p=>p.origin_cm[2]))].sort((a,b)=>a-b);
 configureViewerTime(e);
 setOptions('layer-selector',[['all','Todos los niveles'],...bases.map((z,i)=>[i,`Nivel ${i+1} · ${num(z,3)} cm`])],'all');
 setOptions('package-selector',e.loaded.map(p=>[p.id,`${p.id} · compartimento ${p.compartment}`]));
 $('pending').innerHTML=e.pending.length?table(['Pedido','Prioridad','Motivo'],e.pending.map(p=>[esc(p.id),esc(p.priority),esc(p.reason)])):'<p>Sin pedidos pendientes.</p>';
 $('coolant').innerHTML=table(['Compartimento','Energía inicial J','Consumida J','Remanente J','Agotamiento'],e.coolant_energy.map(r=>[esc(r.compartment),num(r.initial_j),num(r.consumed_j),num(r.remaining_j),esc(r.exhausted_at?climateClock(r.exhausted_at,e.climate_profile):'No agotado')]));
 renderLayout();renderThermal();
 document.querySelectorAll('#finalists tbody tr').forEach((row,i)=>row.classList.toggle('selected',String(i)===selection));
}
const NS='http://www.w3.org/2000/svg';
function svgNode(tag,attrs={},text){const n=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n;}
function svgRoot(target,box,title){const svg=svgNode('svg',{viewBox:box,role:'img','aria-label':title});svg.append(svgNode('title',{},title));$(target).replaceChildren(svg);return svg;}
// Proyección ortográfica: las dimensiones y posiciones proceden del evaluador.
function isoPoint(x,y,z){return [(x-y)*0.866,(x+y)*0.5-z];}
function isoPolygon(svg,points,attrs){svg.append(svgNode('polygon',{points:points.map(p=>isoPoint(...p).join(',')).join(' '),...attrs}));}
function isoBox(svg,x,y,z,l,w,h,fill,label,dashed=false){
 const edge={stroke:'#121414','stroke-width':0.55,'stroke-linejoin':'round',...(dashed?{'stroke-dasharray':'2 1'}:{})};
 const group=svgNode('g',{'aria-label':label});group.append(svgNode('title',{},label));
 isoPolygon(group,[[x,y,z],[x+l,y,z],[x+l,y,z+h],[x,y,z+h]],{...edge,fill,opacity:.86});
 isoPolygon(group,[[x+l,y,z],[x+l,y+w,z],[x+l,y+w,z+h],[x+l,y,z+h]],{...edge,fill,opacity:.64});
 isoPolygon(group,[[x,y,z+h],[x+l,y,z+h],[x+l,y+w,z+h],[x,y+w,z+h]],{...edge,fill,opacity:1});
 svg.append(group);
}
function renderIsometric(e,packages){
 const c=e.candidate,L=c.exterior.length,W=c.exterior.width,H=c.exterior.height,b=c.body_mm/10,d=c.divider_mm/10;
 const x1=c.door1_mm/10,xd=x1+e.interiors_cm[0].length,x2=xd+d;
 const corners=[];for(const x of [0,L])for(const y of [0,W])for(const z of [0,H])corners.push(isoPoint(x,y,z));
 const xs=corners.map(p=>p[0]),ys=corners.map(p=>p[1]),pad=22;
 const minX=Math.min(...xs)-pad,minY=Math.min(...ys)-pad,maxX=Math.max(...xs)+pad,maxY=Math.max(...ys)+pad;
 const svg=svgRoot('layout',`${minX} ${minY} ${maxX-minX} ${maxY-minY}`,'Perspectiva isométrica del contenedor, vista con paredes recortadas; no valida descarga ni estabilidad');
 // Aristas exteriores discontinuas: muestran el volumen completo sin ocultar el interior.
 const frame=svgNode('g',{fill:'none',stroke:'#9a9e9a','stroke-width':.45,'stroke-dasharray':'2 2'});
 for(const points of [[[0,0,0],[L,0,0],[L,W,0],[0,W,0],[0,0,0]],[[0,0,H],[L,0,H],[L,W,H],[0,W,H],[0,0,H]],[[0,0,0],[0,0,H]],[[L,0,0],[L,0,H]],[[0,W,0],[0,W,H]],[[L,W,0],[L,W,H]]])
  frame.append(svgNode('polyline',{points:points.map(p=>isoPoint(...p).join(',')).join(' ')}));
 svg.append(frame);
 // Planta de cada cámara y divisor: sin paredes opacas que oculten los pedidos.
 for(const [x,s] of [[x1,e.interiors_cm[0]],[x2,e.interiors_cm[1]]])
  isoPolygon(svg,[[x,b,b],[x+s.length,b,b],[x+s.length,b+s.width,b],[x,b+s.width,b]],{fill:'#434645',stroke:'#b8bcb9','stroke-width':.6});
 isoBox(svg,xd,b,b,d,e.interiors_cm[0].width,Math.min(e.interiors_cm[0].height,e.interiors_cm[1].height),'#858986','Divisor');
 const objects=[...e.coolant_reservations.map(p=>({...p,coolant:true})),...packages.map(p=>({...p,coolant:false}))];
 objects.sort((a,b)=>(a.compartment===1?x1:x2)+a.origin_cm[0]+a.origin_cm[1]+a.origin_cm[2] - ((b.compartment===1?x1:x2)+b.origin_cm[0]+b.origin_cm[1]+b.origin_cm[2]));
 for(const p of objects){const [ox,oy,oz]=p.origin_cm,[l,w,h]=p.size_cm,x=(p.compartment===1?x1:x2)+ox,y=b+oy,z=b+oz;
  const color=p.coolant?'#779db6':layoutColor(e,p);
  isoBox(svg,x,y,z,l,w,h,color,`${p.coolant?'Refrigerante':p.id} · C${p.compartment} · origen ${p.origin_cm.map(v=>num(v,2)).join(', ')} cm · medidas ${p.size_cm.map(v=>num(v,2)).join(' × ')} cm`,p.coolant);
  if(!p.coolant&&l>=18&&w>=12){const [tx,ty]=isoPoint(x+l/2,y+w/2,z+h);svg.append(svgNode('text',{x:tx,y:ty,'text-anchor':'middle','dominant-baseline':'central',fill:'#111','font-size':Math.min(3.5,l/5,w/3),'font-family':'monospace'},p.id));}
 }
 for(const [x,label] of [[0,'PUERTA 1'],[L,'PUERTA 2']]){const [px,py]=isoPoint(x,W/2,0);svg.append(svgNode('text',{x:px,y:py+9,fill:'#eeeeea','font-size':3.5,'font-family':'monospace','text-anchor':'middle'},label));}
}
function configureViewerTime(e){
 const ref=e.round_reference||view.scenario,start=FrioViewer3D.clockValue(ref.departure),end=FrioViewer3D.clockValue(ref.end);
 viewerStart=Number.isFinite(start)?start:0;viewerTime=viewerStart;
 const slider=$('viewer-time');slider.min=0;slider.max=Math.max(0,Math.ceil((end-viewerStart)/1000))||0;slider.value=0;slider.disabled=!Number.isFinite(start)||!Number.isFinite(end)||end<start;
 setOptions('viewer-stop',[['','Desde la salida'],...(ref.stops||[]).map(s=>[
  String(Math.max(0,Math.round((FrioViewer3D.clockValue(s.arrival)-viewerStart)/1000))),
  `${s.id} · ${climateClock(s.arrival,e.climate_profile||climateMeta())}`])],'');
}
function layoutColor(e,p){return FrioViewer3D.describe(e,view.scenario,p,$('layout-color').value,viewerTime).color;}
function renderLegend(e){
 const target=$('layout-legend');target.replaceChildren(document.createTextNode('Leyenda: '));
 for(const item of FrioViewer3D.legend(e,view.scenario,$('layout-color').value)){
  const swatch=document.createElement('span');swatch.className='legend-swatch';swatch.style.backgroundColor=item.color;swatch.setAttribute('aria-hidden','true');target.append(swatch,document.createTextNode(item.label+' '));
 }
}
function updateViewerDetails(id){
 const p=design.loaded.find(p=>p.id===id);if(!p)return;
 const d=FrioViewer3D.describe(design,view.scenario,p,$('layout-color').value,viewerTime);
 $('viewer-selected').textContent=`${p.id} · C${p.compartment} · parada ${d.stop} · prioridad ${p.priority} · origen ${p.origin_cm.map(v=>num(v,2)).join(', ')} cm · temperatura ${d.temp==null?'sin dato':num(d.temp,2)+' °C'}${d.min==null||d.max==null?'':` · rango [${num(d.min,1)}, ${num(d.max,1)}] °C`}.`;
}
function renderViewer(e,packages){
 const slider=$('viewer-time');viewerTime=viewerStart+Number(slider.value)*1000;
 const iso=new Date(viewerTime).toISOString(),meta=e.climate_profile||climateMeta();
 $('viewer-clock').textContent=meta.time_basis==='utc'?climateLocalParts(iso,meta.timezone):iso.replace('T',' ').slice(0,19);
 const previous=(e.events||[]).filter(ev=>FrioViewer3D.clockValue(ev.time)<=viewerTime).sort((a,b)=>FrioViewer3D.clockValue(a.time)-FrioViewer3D.clockValue(b.time));
 const latest=previous.at(-1),at=latest&&FrioViewer3D.clockValue(latest.time);
 const simultaneous=latest?previous.filter(ev=>FrioViewer3D.clockValue(ev.time)===at):[];
 $('viewer-event').textContent=latest?`Último evento · ${climateClock(latest.time,meta)}: ${simultaneous.map(ev=>ev.type==='opening'?`apertura C${ev.compartment} (${ev.duration_seconds} s)`:`entrega ${ev.package_id}`).join(' · ')}.`:'Antes de la primera apertura o entrega.';
 try{
  if(!layoutViewer){layoutViewer=new FrioViewer3D.Viewer($('viewer3d'),id=>{$('package-selector').value=id;renderThermal();updateViewerDetails(id);});layoutViewer.update(e,view.scenario,$('layout-color').value,viewerTime,packages);layoutViewer.reset();}
  else {layoutViewer.update(e,view.scenario,$('layout-color').value,viewerTime,packages);layoutViewer.resize();}
  updateViewerDetails($('package-selector').value);
  return true;
 }catch(err){layoutViewer?.dispose();layoutViewer=null;$('viewer3d').hidden=true;$('viewer-controls').hidden=true;$('layout').hidden=false;renderIsometric(e,packages);$('layout-caption').textContent=`Vista 3D no disponible (${err.message}). Se muestra la perspectiva isométrica; también puedes usar el plano superior.`;return false;}
}
function disposeLayoutViewer(){
 if(layoutViewer){layoutViewer.dispose();layoutViewer=null;}
}
function renderLayout(){
 const e=design,c=e.candidate,L=c.exterior.length,W=c.exterior.width,b=c.body_mm/10,d=c.divider_mm/10,t1=c.door1_mm/10,t2=c.door2_mm/10;
 const s=e.interiors_cm,x1=t1,xd=x1+s[0].length,x2=xd+d;
 const bases=[...new Set(e.loaded.map(p=>p.origin_cm[2]))].sort((a,b)=>a-b), layer=$('layer-selector').value;
 const packages=e.loaded.filter(p=>layer==='all'||p.origin_cm[2]===bases[Number(layer)]).sort((a,b)=>a.origin_cm[2]-b.origin_cm[2]);
 const is3d=$('layout-view').value==='3d';if(!is3d)disposeLayoutViewer();$('viewer3d').hidden=!is3d;$('viewer-controls').hidden=!is3d;$('layout').hidden=is3d;
 renderLegend(e);
 if(is3d){
  if(renderViewer(e,packages))$('layout-caption').textContent='Geometría simulada: los pedidos entregados se ocultan en el momento de su evento, sin animar una trayectoria. El orden y apoyo validados están en la tabla de descarga. El color térmico usa la última muestra disponible y no certifica el estado real.';
  $('placements').innerHTML=table(['Pedido','C','Origen X, Y, Z (cm)','Dimensiones orientadas L, W, H (cm)'],e.loaded.map(p=>[esc(p.id),esc(p.compartment),p.origin_cm.map(v=>num(v,3)).join(', '),p.size_cm.map(v=>num(v,3)).join(' × ')]));updateDownload();return;
 }
 if($('layout-view').value==='isometric'){
  renderIsometric(e,packages);
  $('layout-caption').textContent=`${packages.length} de ${e.loaded.length} pedidos en este nivel. Paredes recortadas para ver el interior; algunas piezas pueden quedar ocultas por la perspectiva. Consulta el plano superior y las coordenadas para inspección precisa.`;
  $('placements').innerHTML=table(['Pedido','C','Origen X, Y, Z (cm)','Dimensiones orientadas L, W, H (cm)'],e.loaded.map(p=>[esc(p.id),esc(p.compartment),p.origin_cm.map(v=>num(v,3)).join(', '),p.size_cm.map(v=>num(v,3)).join(', ')]));
  updateDownload();return;
 }
 const svg=svgRoot('layout',`-12 -17 ${L+24} ${W+40}`,'Vista superior a escala del contenedor; X largo, Y ancho; coordenadas en centímetros');
 svg.append(svgNode('rect',{x:0,y:0,width:L,height:W,fill:'#363636',stroke:'#dddddd','stroke-width':0.6}));
 [[x1,s[0]],[x2,s[1]]].forEach(([x,s],i)=>{
  svg.append(svgNode('rect',{x,y:b,width:s.length,height:s.width,fill:'#454545',stroke:'#aaaaaa','stroke-width':.4}));
  svg.append(svgNode('text',{x:x+s.length/2,y:-6,'text-anchor':'middle',class:'layout-label'},`C${i+1} · ${num(s.length,2)} × ${num(s.width,2)} cm`));
 });
 svg.append(svgNode('rect',{x:xd,y:b,width:d,height:s[0].width,fill:'#878787'}));
 [[0,t1,'Puerta 1'],[L-t2,t2,'Puerta 2']].forEach(([x,width,label])=>{
  svg.append(svgNode('rect',{x,y:b,width,height:s[0].width,fill:'#b0b0b0'}));
  svg.append(svgNode('text',{x:x+width/2,y:W+9,'text-anchor':'middle',class:'layout-label'},label));
 });
 for(const p of e.coolant_reservations){const x=(p.compartment===1?x1:x2)+p.origin_cm[0],y=b+p.origin_cm[1];
  svg.append(svgNode('rect',{x,y,width:p.size_cm[0],height:p.size_cm[1],fill:'#d0d0d0','fill-opacity':.6,stroke:'#eeeeee','stroke-dasharray':'2 1','stroke-width':.3}));}
 for(const p of packages){const x=(p.compartment===1?x1:x2)+p.origin_cm[0],y=b+p.origin_cm[1];
   const rect=svgNode('rect',{x,y,width:p.size_cm[0],height:p.size_cm[1],fill:layoutColor(e,p),'fill-opacity':.72,stroke:'#262626','stroke-width':.5});
   rect.append(svgNode('title',{},`${p.id} · C${p.compartment} · origen ${p.origin_cm.map(v=>num(v,3)).join(', ')} cm · tamaño ${p.size_cm.map(v=>num(v,3)).join(' × ')} cm`));svg.append(rect);
   svg.append(svgNode('text',{x:x+1,y:y+4,class:'layout-id'},p.id));svg.append(svgNode('text',{x:x+1,y:y+8,class:'layout-id'},`Z ${num(p.origin_cm[2],2)}`));
 }
 svg.append(svgNode('text',{x:L/2,y:W+18,'text-anchor':'middle',class:'layout-label'},`Largo exterior ${num(L,2)} cm · ancho ${num(W,2)} cm · X →, Y ↓`));
 $('layout-caption').textContent=`${packages.length} de ${e.loaded.length} paquetes visibles. Rectángulos con borde discontinuo: refrigerante. En vista de todas las bases, las proyecciones pueden superponerse; usa el selector de altura y la tabla para distinguirlas.`;
 $('placements').innerHTML=table(['Pedido','C','Origen X, Y, Z (cm)','Dimensiones orientadas L, W, H (cm)'],e.loaded.map(p=>[esc(p.id),esc(p.compartment),p.origin_cm.map(v=>num(v,3)).join(', '),p.size_cm.map(v=>num(v,3)).join(', ')]));
 updateDownload();
}
/* Para series largas conservamos extremos por tramo y cortes de la curva; el JSON nunca se reduce. */
function plotSamples(values){
 if(values.length<=1200)return values;
 const result=[],stride=Math.ceil(values.length/400);
 let block=[];
 function flush(){
  if(!block.length)return;
  let min=0,max=0;
  for(let i=1;i<block.length;i++){
   if(block[i].y<block[min].y) min=i;
   if(block[i].y>block[max].y) max=i;
  }
  for(const i of [...new Set([0,min,max,block.length-1])].sort((a,b)=>a-b))result.push(block[i]);
  block=[];
 }
 for(const p of values){
  if(!Number.isFinite(p.y)){flush();if(result.length&&Number.isFinite(result.at(-1).y))result.push(p);continue;}
  block.push(p);
  if(block.length===stride)flush();
 }
 flush();
 return result;
}
/* Gráficas SVG locales; null rompe las líneas y no se interpreta como cero. */
function chart(target,curves,{xLabel='Evaluaciones',yLabel='Aptitud',timeAxis=false,timeZone='UTC',horizontal=[],vertical=[],points=[]}={}){
 const svg=svgRoot(target,'0 0 860 300',`${yLabel} por ${xLabel}`),pad={l:68,r:25,t:25,b:52},width=767,height=223;
 let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity;
 function include(x,y){
   if(Number.isFinite(x)){xmin=Math.min(xmin,x);xmax=Math.max(xmax,x);}
   if(Number.isFinite(y)){ymin=Math.min(ymin,y);ymax=Math.max(ymax,y);}
 }
 for(const curve of curves) for(const p of curve.values) if(Number.isFinite(p.y)) include(p.x,p.y);
 for(const event of vertical) include(event.x,null);
 for(const limit of horizontal) include(null,limit.y);
 if(!Number.isFinite(xmin)||!Number.isFinite(ymin)){svg.append(svgNode('text',{x:100,y:120,class:'chart-title'},'Sin valores válidos para graficar'));return;}
 if(xmin===xmax)xmax=xmin+1;
 const margin=Math.max(.01,(ymax-ymin)*.14);ymin-=margin;ymax+=margin;
 const X=x=>pad.l+(x-xmin)/(xmax-xmin)*width,Y=y=>pad.t+height-(y-ymin)/(ymax-ymin)*height;
 for(let i=0;i<=4;i++){const y=ymin+(ymax-ymin)*i/4,x=xmin+(xmax-xmin)*i/4;
  svg.append(svgNode('line',{x1:pad.l,x2:pad.l+width,y1:Y(y),y2:Y(y),class:'chart-grid'}));
  svg.append(svgNode('text',{x:pad.l-10,y:Y(y)+4,'text-anchor':'end',class:'chart-text'},num(y,2)));
  const label=timeAxis?new Intl.DateTimeFormat('es-MX',{timeZone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(x)):num(x,0);
  svg.append(svgNode('text',{x:X(x),y:height+pad.t+22,'text-anchor':'middle',class:'chart-text'},label));
 }
 for(const h of horizontal){svg.append(svgNode('line',{x1:pad.l,x2:pad.l+width,y1:Y(h.y),y2:Y(h.y),stroke:h.color||'#bbbbbb','stroke-width':1.5,'stroke-dasharray':'6 4'}));svg.lastChild.append(svgNode('title',{},`Límite ${h.y} °C`));}
 for(const v of vertical){svg.append(svgNode('line',{x1:X(v.x),x2:X(v.x),y1:pad.t,y2:pad.t+height,stroke:v.color,'stroke-width':1.5,'stroke-dasharray':v.label.startsWith('Entrega')?'1 3':'3 3'}));
   const title=svgNode('title',{},v.label);svg.lastChild.append(title);}
 for(const [curveIndex,c] of curves.entries()){let segment=[];const flush=()=>{if(segment.length){const poly=svgNode('polyline',{points:segment.join(' '),fill:'none',stroke:c.color,'stroke-width':2.4,'stroke-dasharray':curveIndex?'7 4':'none'});poly.append(svgNode('title',{},c.label));svg.append(poly);segment=[];}};
  const plotted=plotSamples(c.values);
  for(const p of plotted){if(!Number.isFinite(p.y)){flush();continue;}segment.push(`${X(p.x)},${Y(p.y)}`);}flush();
  for(const p of plotted.filter(p=>Number.isFinite(p.y))){const dot=svgNode('circle',{cx:X(p.x),cy:Y(p.y),r:c.values.length>60?1:2.8,fill:c.color});dot.append(svgNode('title',{},`${c.label}: ${num(p.y,4)} · ${timeAxis?new Intl.DateTimeFormat('es-MX',{timeZone,hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).format(new Date(p.x)):p.x}`));svg.append(dot);}
 }
 for(const p of points){const x=X(p.x),y=Y(p.y);svg.append(svgNode('path',{d:`M ${x-5} ${y-5} L ${x+5} ${y+5} M ${x+5} ${y-5} L ${x-5} ${y+5}`,stroke:'#ffffff','stroke-width':2}));}
 svg.append(svgNode('text',{x:20,y:15,class:'chart-title'},yLabel));svg.append(svgNode('text',{x:pad.l+width/2,y:290,'text-anchor':'middle',class:'chart-text'},xLabel));
}
function renderThermal(){
 const id=$('package-selector').value,p=design.package_results.find(p=>p.id===id),definition=view.scenario.packages.find(p=>p.id===id);
 if(!p||!definition){$('thermal-chart').replaceChildren();$('thermal-note').textContent='No hay paquetes cargados para graficar.';updateDownload();return;}
 const rows=(design.temperature_series[id]||[]).filter(row=>row.time<=p.delivery_time),violation=p.first_violation;
 const maxStep=design.thermal_settings?.max_step_seconds??60, capped=design.trace?.mode==='capped';
 const points=rows.flatMap((row,i)=>{const x=stamp(row.time),prev=i>0?stamp(rows[i-1].time):x;
  return capped&&x-prev>maxStep*1000+1?[{x:(prev+x)/2,y:null},{x,y:row.temperature_c}]:[{x,y:row.temperature_c}];});
 const events=design.events.filter(e=>e.type==='opening'&&e.compartment===p.compartment&&e.time<=p.delivery_time);
 const meta=design.climate_profile||climateMeta(),timeZone=meta.time_basis==='utc'?meta.timezone:'UTC';
 $('thermal-note').textContent=`${id} · C${p.compartment} · rango [${definition.min_c}, ${definition.max_c}] °C · entrega ${climateClock(p.delivery_time,meta)}. Aperturas: ${events.map(e=>climateClock(e.time,meta)+' ('+e.duration_seconds+' s)').join(', ')||'ninguna'}. ${violation?`Primera desviación por ${violation.reason}: ${climateClock(violation.time,meta)}; detectada a ${climateClock(violation.detected_at,meta)} con ${num(violation.temperature_c,3)} °C.`:'Conserva ambos límites desde la salida hasta la entrega.'} ${p.thermal_margin_c==null?'':`Margen mínimo ${num(p.thermal_margin_c,3)} °C.`} ${p.near_limit?'Resultado marginal: sensible al paso numérico.':''} ${capped?'Vista recortada; el informe conserva extremos y permite regenerar la traza íntegra.':''}`;
 chart('thermal-chart',[{label:id,color:'#f2f2f2',values:points}],{
  xLabel:'Hora local · '+climateDate(p.delivery_time,meta),yLabel:'Temperatura °C',timeAxis:true,timeZone,
  horizontal:[{y:definition.min_c},{y:definition.max_c}],
  vertical:[...events.map(e=>({x:stamp(e.time),color:'#bdbdbd',label:`Apertura C${e.compartment} ${climateClock(e.time,meta)} · ${e.duration_seconds} s`})),{x:stamp(p.delivery_time),color:'#eeeeee',label:'Entrega '+climateClock(p.delivery_time,meta)}],
  points:violation?[{x:stamp(violation.time),y:violation.time_method==='linear_step_crossing'?(violation.reason==='calor'?definition.max_c:definition.min_c):violation.temperature_c}]:[]});updateDownload();
}
function renderHistory(){
 $('history-title').textContent=run.method==='genetic'?'Evolución del AG · población por generación':'Búsqueda aleatoria · lotes de evaluaciones';
 chart('history-chart',[{label:'Mejor válido',color:'#f2f2f2',values:run.history.map(h=>({x:h.generation,y:h.best_valid_fitness}))},{label:'Promedio válido',color:'#aaaaaa',values:run.history.map(h=>({x:h.generation,y:h.mean_valid_fitness}))}],{xLabel:run.method==='genetic'?'Generación':'Lote'});
 $('history-table').innerHTML=table(['Generación / lote','Válidos / población','Mejor válido','Promedio válido','Evaluaciones acumuladas'],run.history.map(h=>[esc(h.generation),`${h.valid_count} / ${h.population_count}`,num(h.best_valid_fitness,6),num(h.mean_valid_fitness,6),esc(h.evaluations_so_far)]));
}
function renderCommonHistory(){
 if(!view.report.runs)return;
 const pair=runs.filter(r=>r.parameters.seed===run.parameters.seed);
 chart('common-history',pair.map(r=>({label:r.method==='genetic'?'AG':'Aleatoria',color:r.method==='genetic'?'#f2f2f2':'#aaaaaa',values:r.history.map(h=>({x:h.evaluations_so_far,y:h.best_so_far}))})),{xLabel:`Evaluaciones acumuladas · semilla ${run.parameters.seed}`});
}
function updateDownload(){
 if(!view?.download_url)return;
 const query=new URLSearchParams({run_index:$('run-selector').value,design:selection,package_id:$('package-selector').value,base_z_layer:$('layer-selector').value});
 $('download').href=view.download_url+'?'+query;
 $('download').download=`frioporturnos-${view.origin==='saved'?'guardado':'nuevo'}-${view.scenario_id}.json`;
}
async function init(){try{
 $('cancel-job').addEventListener('click',cancelJob);
 $('download').addEventListener('keydown',e=>{if(e.key===' '&&$('download').href){e.preventDefault();$('download').click();}});
 $('view-new-result').addEventListener('click',()=>{$('job-monitor').hidden=true;setPanel('results',true);});
 $('dismiss-job').addEventListener('click',()=>{$('job-monitor').hidden=true;$('nav-'+panel).focus({preventScroll:true});});
 for(const key of ['editor','packages','vehicle','execute','results','catalog']) $('nav-'+key).addEventListener('click',()=>setPanel(key,true));
 $('view-catalog').addEventListener('click',()=>setPanel('catalog',true));
 $('repeat-climate').addEventListener('change',repeatDateLimits);
 $('repeat-form').addEventListener('submit',event=>{
  event.preventDefault();
  if(!view?.job_id||!$('repeat-form').reportValidity())return;
  startJob({repeat_of:view.job_id,climate:$('repeat-climate').value,date:$('repeat-date').value},'climate');
 });
 $('show-base-climate').addEventListener('click',()=>selectClimateResult('base'));
 $('show-repeat-climate').addEventListener('click',()=>selectClimateResult('repeat'));
 options=await api('/api/options');setOptions('scenario',options.scenarios.map(s=>[s.id,s.label]),'demo');scenarioChanged();
 setOptions('algorithm-variant',(options.algorithm_variants||[{id:'classic',label:'Clásico · Fase 3'},{id:'enhanced',label:'Mejorado · SBX y diversidad'},{id:'nsga2',label:'Multiobjetivo NSGA-II · Pareto'}]).map(v=>[v.id,v.label]),'classic');
 setOptions('packing-policy',(options.packing_policies||[{id:'preference_genes',label:'Evolución de claves continuas'},{id:'bilevel',label:'Bi-nivel voraz'}]).map(v=>[v.id,v.label]),'preference_genes');
 setOptions('capacity-model',(options.capacity_models||[{id:'fixed',label:'Fija · 8,000 J/K'},{id:'dynamic',label:'Dinámica'}]).map(v=>[v.id,v.label]),'fixed');
 for(const saved of options.saved){const b=document.createElement('button');b.type='button';b.textContent=saved.label;b.addEventListener('click',()=>openSaved(saved.id));$('saved-buttons').append(b);}
 $('scenario').addEventListener('change',scenarioChanged);$('climate').addEventListener('change',inputContext);
 $('run-form').addEventListener('submit',e=>{e.preventDefault();execute('genetic');});$('compare-button').addEventListener('click',()=>execute('compare'));
 $('run-selector').addEventListener('change',selectRun);$('design-selector').addEventListener('change',selectDesign);
 $('layer-selector').addEventListener('change',renderLayout);$('layout-view').addEventListener('change',renderLayout);$('package-selector').addEventListener('change',()=>{renderThermal();if(design)updateViewerDetails($('package-selector').value);});
 $('layout-color').addEventListener('change',renderLayout);$('viewer-time').addEventListener('input',renderLayout);$('viewer-stop').addEventListener('change',()=>{$('viewer-time').value=$('viewer-stop').value||0;renderLayout();});$('viewer-reset').addEventListener('click',()=>layoutViewer?.reset());
 try{
  roundEditor.init(options,await api('/api/catalog'),request=>startJob(request,'custom'));
  customReady=true;
  initPreparedScenarios();
 }catch(e){
  $('editor-status').textContent='No se pudo cargar el editor ni su catálogo. Las demostraciones siguen disponibles.';
  $('catalog-content').textContent=e.message;
 }
 await openSaved('initial',false);
 }catch(e){
  error(e.message);
  $('editor-status').textContent='No se pudo conectar al servidor local.';
 }}

init();
