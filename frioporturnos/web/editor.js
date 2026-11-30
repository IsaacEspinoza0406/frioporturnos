/* Editor local de escenarios. Los campos dinámicos guardan un borrador ajeno a los resultados. */
'use strict';

const roundEditor = (() => {
  const stopFields = [
    ['id', 'Identificador de la parada', 'text'],
    ['arrival', 'Fecha y hora prevista', 'datetime-local'],
    ['opening_seconds', 'Apertura (segundos)', 'number', 0],
  ];
  const packageFields = [
    ['id', 'Identificador del pedido', 'text'],
    ['stop_id', 'Parada de entrega', 'select'],
    ['mass_kg', 'Masa (kg)', 'number', 0.01],
    ['size.length', 'Largo (cm)', 'number', 0.1],
    ['size.width', 'Ancho (cm)', 'number', 0.1],
    ['size.height', 'Alto (cm)', 'number', 0.1],
    ['priority', 'Prioridad', 'number', 0.000001],
    ['window_start', 'Inicio de ventana de recepción', 'datetime-local'],
    ['window_end', 'Fin de ventana de recepción', 'datetime-local'],
    ['initial_c', 'Temperatura inicial (°C)', 'number'],
    ['min_c', 'Temperatura mínima (°C)', 'number'],
    ['max_c', 'Temperatura máxima (°C)', 'number'],
  ];
  const $id = id => document.getElementById(id);
  const value = id => $id(id).value;
  const number = id => $id(id).valueAsNumber;
  const localText = time => time?.replace('T', ' ') || '';
  const esNumber = new Intl.NumberFormat('es-MX',{maximumFractionDigits:8});
  let config, nextKey=1, stops=[], packages=[];
  let climates=[], catalog, maxPackages=200, maxStops=80, maxId=48;

  const timeInputs=[
    ['round-departure','departure-offset-label','departure-offset'],
    ['round-end','end-offset-label','end-offset'],
  ];
  const draftFields=['round-climate','round-refrigerant','round-departure','round-end','departure-offset','end-offset',
    'vehicle-length','vehicle-width','vehicle-height','vehicle-mass','vehicle-coolant','weight-completeness',
    'weight-cost','weight-mass','reference-cost','reference-mass','custom-algorithm-variant','custom-packing-policy','custom-capacity-model','custom-seed','custom-population','custom-budget'];
  let draftStore, pendingDraft, currentZone, dirty=false, scenarioInfo=null, scenarioBaseline=null;
  const zoneFormats=new Map(), offsetCache=new Map();
  const packageFilterThreshold=10;

  function create(tag, name, text) {
    const node=document.createElement(tag);
    if(name) node.className=name;
    if(text!==undefined) node.textContent=text;
    return node;
  }
  function choices(control, pairs, selected) {
    control.replaceChildren(...pairs.map(([id,label])=>new Option(label,id)));
    if(selected!==undefined) control.value=selected;
  }
  function localStamp(utc, zone) {
    if(!utc||!zone) return '';
    const parts=Object.fromEntries(zoneFormat(zone).formatToParts(new Date(utc)).map(p=>[p.type,p.value]));
    return `${parts.year}-${parts.month}-${parts.day}T${parts.hour}:${parts.minute}`;
  }
  function zoneFormat(zone) {
    if(!zoneFormats.has(zone))zoneFormats.set(zone,new Intl.DateTimeFormat('en-CA',{
      timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',
    }));
    return zoneFormats.get(zone);
  }
  function offsetCandidates(local, zone) {
    if(!local||!zone) return [];
    const target=local.slice(0,16),wall=Date.parse(target+':00Z'),offsets=new Set();
    const key=zone+'|'+target;
    if(offsetCache.has(key))return offsetCache.get(key);
    const format=zoneFormat(zone);
    for(let h=-36;h<=36;h+=3){
      const sample=wall+h*3600000,parts=Object.fromEntries(format.formatToParts(new Date(sample)).map(p=>[p.type,p.value]));
      const localWall=Date.UTC(Number(parts.year),Number(parts.month)-1,Number(parts.day),Number(parts.hour),Number(parts.minute),Number(parts.second));
      offsets.add(Math.round((localWall-sample)/60000));
    }
    const matches=[];
    for(const offset of offsets){
      const candidate=new Date(wall-offset*60000);
      if(localStamp(candidate.toISOString(),zone)===target){
        const sign=offset<0?'-':'+';const abs=Math.abs(offset);
        matches.push(`${sign}${String(Math.floor(abs/60)).padStart(2,'0')}:${String(abs%60).padStart(2,'0')}`);
      }
    }
    const result=[...new Set(matches)].sort();
    if(offsetCache.size>=2048)offsetCache.delete(offsetCache.keys().next().value);
    offsetCache.set(key,result);
    return result;
  }
  function localTimeIssue(value,candidates,zone) {
    return zone&&value&&!candidates.length?'Esta hora no existe en la zona de la capital. Cámbiala para continuar.':'';
  }
  function appendOffsetChoice(wrapper, field, record, input) {
    const zone=selectedClimate()?.timezone;
    const candidates=offsetCandidates(input.value,zone);
    const label=create('div','time-offset-label','Desfase UTC (hora repetida)');
    const select=create('select');
    select.setAttribute('aria-label',`Desfase UTC para ${field} si la hora local se repite`);
    const chosen=candidates.length===2&&candidates.includes(record.data[field+'_offset'])?record.data[field+'_offset']:'';
    record.data[field+'_offset']=chosen;
    choices(select,[['','Elige desfase…'],...candidates.map(offset=>[offset,offset])],chosen);
    label.hidden=candidates.length!==2;
    select.required=candidates.length===2;
    select.dataset.timeOffsetFor=field;
    label.append(select);wrapper.append(label);
    const issue=localTimeIssue(input.value,candidates,zone);
    input.setCustomValidity(issue);
    const hint=create('small','time-issue',issue);
    hint.id=`time-issue-${record.key}-${field}`;
    hint.hidden=!issue;
    input.setAttribute('aria-describedby',hint.id);
    wrapper.append(hint);
  }
  function requestTime(raw, offset) { return raw&&offset?raw+offset:raw; }
  function refreshStaticOffset(inputId, labelId, selectId, previous='') {
    const input=$id(inputId),label=$id(labelId),select=$id(selectId),zone=selectedClimate()?.timezone;
    const candidates=offsetCandidates(input.value,zone);
    choices(select,[['','Elige desfase…'],...candidates.map(offset=>[offset,offset])],
      candidates.length===2&&candidates.includes(previous)?previous:'');
    label.hidden=candidates.length!==2;
    select.required=candidates.length===2;
    input.setCustomValidity(localTimeIssue(input.value,candidates,zone));
  }
  function refreshClimateMessage() {
    const status=$id('climate-status');
    if(!selectedClimate()?.downloaded){status.textContent='Perfil no disponible en este equipo.';return;}
    const bad=timeInputs.map(([id])=>$id(id)).find(input=>!input.validity.valid && !!input.value);
    if(bad?.validity.rangeUnderflow||bad?.validity.rangeOverflow){
      const field=bad.id==='round-departure'?'La salida':'El fin de la ronda';
      status.textContent=`${field} está fuera de las fechas disponibles para esta capital.`;
    } else {
      status.textContent=bad?.validationMessage||'';
    }
  }
  function addWallMinutes(value, minutes) {
    return value ? new Date(Date.parse(value+'Z')+minutes*60000).toISOString().slice(0,16) : '';
  }
  function selectedClimate() { return climates.find(profile=>profile.id===value('round-climate')); }
  function configureSelectedClimate() {
    const profile=selectedClimate();
    currentZone=profile?.timezone;
    const ready=!!profile?.downloaded;
    $id('custom-run').disabled=$id('custom-compare').disabled=!ready;
    $id('coverage-details').hidden=!ready;
    for(const [id] of timeInputs) {
      const field=$id(id);
      field.min=ready?localStamp(profile.period_start,profile.timezone):'';
      field.max=ready?localStamp(profile.period_end,profile.timezone):'';
    }
    refreshCoverage();
    refreshClimateMessage();
  }
  function climateChanged(previousZone) {
    const sameZone=previousZone===selectedClimate()?.timezone;
    if(!sameZone){
      for(const record of [...stops,...packages]){
        for(const field of ['arrival_offset','window_start_offset','window_end_offset'])
          if(Object.hasOwn(record.data,field)) record.data[field]='';
      }
    }
    for(const [id,label,offset] of timeInputs) refreshStaticOffset(id,label,offset,sameZone?value(offset):'');
    configureSelectedClimate();
    renderRows();
  }
  function draftMessage(message){$id('draft-status').textContent=message;}
  function captureDraft(){
    const doc={version:1,fields:Object.fromEntries(draftFields.map(id=>[id,value(id)])),stops,packages};
    if(scenarioInfo&&scenarioBaseline)doc.scenario={id:scenarioInfo.id,baseline:scenarioBaseline};
    return doc;
  }
  function draftSignature(){
    const doc=captureDraft();
    return JSON.stringify({fields:doc.fields,stops:doc.stops,packages:doc.packages});
  }
  function refreshScenarioContext(){
    $id('scenario-context').hidden=!scenarioInfo;
    if(!scenarioInfo)return;
    $id('scenario-loaded-title').textContent=scenarioInfo.title;
    $id('scenario-loaded-purpose').textContent=scenarioInfo.objective;
    $id('scenario-loaded-change').textContent=scenarioInfo.change+' '+scenarioInfo.observe;
    $id('scenario-modified').textContent=draftSignature()===scenarioBaseline
      ?'Configuración original del escenario.':'Configuración modificada respecto al escenario original.';
  }
  function refreshVariantHint() {
    const select=$id('custom-algorithm-variant'), hint=$id('algorithm-variant-hint'), applyBtn=$id('apply-enhanced-budget');
    if(!select||!hint||!applyBtn) return;
    const enhanced=select.value==='enhanced';
    const suggested=config?.recommended_enhanced_budget||500;
    hint.textContent=enhanced
      ? `Modo mejorado activo: usa cruce SBX, torneo sin reemplazo, mutación reflexiva adaptativa, ranking de factibilidad y archivo diverso. Se sugieren al menos ${suggested} evaluaciones.`
      : select.value==='nsga2' ? 'Modo NSGA-II: busca compromisos entre cumplimiento, costo y masa; no existe un ganador universal.' : 'Modo clásico activo: conserva los operadores de Fase 3.';
    applyBtn.hidden=!enhanced || Number($id('custom-budget').value)>=suggested;
  }
  function applyDraft(draft) {
    for(const id of draftFields) if(!id.endsWith('-offset')) $id(id).value=draft.fields[id];
    for(const [id,label,offset] of timeInputs) refreshStaticOffset(id,label,offset,draft.fields[offset]);
    stops=draft.stops;packages=draft.packages;
    nextKey=1+Math.max(...[...stops,...packages].map(row=>Number(row.key)));
    $id('stop-rows').replaceChildren();$id('package-rows').replaceChildren();
    configureSelectedClimate();renderRows(stops[0].key);renderRows(packages[0].key);
    refreshVariantHint();
    note('');
  }
  function loadScenario(item){
    if((dirty||pendingDraft)&&!window.confirm('¿Reemplazar la ronda actual y el borrador guardado con este escenario?'))return false;
    const draft=scenarioLoader.convert(item.request);
    pendingDraft=null;$id('restore-draft').hidden=true;
    scenarioInfo=item;scenarioBaseline=null;
    applyDraft(draft);
    scenarioBaseline=draftSignature();
    refreshScenarioContext();saveDraft();
    return true;
  }
  function saveDraft(){
    dirty=true;
    refreshScenarioContext();
    if(pendingDraft){draftMessage('Hay un borrador anterior sin restaurar. Estos cambios aún no se guardan.');return;}
    try {
      if(!draftStore) throw new Error();
      draftStore.write(captureDraft());
      draftMessage('Borrador guardado en este navegador.');
    } catch(error){
      draftMessage(error.message==='El borrador cambió en otra pestaña'
        ?'El borrador cambió en otra pestaña. Esta versión no se guardó.'
        :'No se pudo guardar el borrador. No cierres la página si necesitas conservarlo.');
    }
  }
  function populateDefaults(){
    $id('custom-form').reset();
    $id('round-climate').value=(climates.find(profile=>profile.downloaded)||climates[0]).id;
    $id('round-refrigerant').selectedIndex=0;
    if($id('custom-algorithm-variant')) $id('custom-algorithm-variant').value='classic';
    if($id('custom-packing-policy')) $id('custom-packing-policy').value='preference_genes';
    if($id('custom-capacity-model')) $id('custom-capacity-model').value='fixed';
    refreshVariantHint();
    nextKey=1;stops=[];packages=[];
    $id('stop-rows').replaceChildren();$id('package-rows').replaceChildren();
    const profile=selectedClimate();
    for(const [id] of timeInputs){
      $id(id).min='';$id(id).max='';
    }
    const first=profile?.downloaded?localStamp(profile.period_start,profile.timezone):'';
    const last=profile?.downloaded?localStamp(profile.period_end,profile.timezone):'';
    $id('round-departure').value=first;
    const end=addWallMinutes(first,120);
    $id('round-end').value=end&&end>last?last:end;
    for(const [id,label,offset] of timeInputs) refreshStaticOffset(id,label,offset);
    addStop(true);addPackage(true);configureSelectedClimate();
  }
  function initDraft(){
    const restore=$id('restore-draft'), reset=$id('new-round');
    const schema={fields:draftFields,stops:stopFields.map(([field])=>field),packages:packageFields.map(([field])=>field),
      climates:climates.map(p=>p.id),refrigerants:Object.keys(catalog.refrigerants),maxStops,maxPackages};
    try {
      draftStore=roundDraft.store(window.localStorage,schema);
      pendingDraft=draftStore.load();
      if(pendingDraft){restore.hidden=false;draftMessage('Hay un borrador guardado en este navegador.');}
    } catch {
      draftMessage('No se pudo leer el borrador guardado.');
    }
    restore.addEventListener('click',()=>{
      if(!pendingDraft || (dirty&&!window.confirm('¿Reemplazar los cambios de esta página con el borrador guardado?'))) return;
      const draft=pendingDraft;
      pendingDraft=null;restore.hidden=true;dirty=false;
      applyDraft(draft);
      scenarioInfo=(config.prepared_scenarios||[]).find(item=>item.id===draft.scenario?.id)||null;
      scenarioBaseline=scenarioInfo&&typeof draft.scenario?.baseline==='string'?draft.scenario.baseline:null;
      refreshScenarioContext();
      note('');draftMessage('Borrador restaurado.');reset.focus();
    });
    reset.addEventListener('click',()=>{
      if((dirty||pendingDraft)&&!window.confirm('¿Iniciar una ronda nueva? Se descartará este borrador.')) return;
      let cleared=true;
      try {if(!draftStore) throw new Error(); draftStore.write(null);}
      catch {cleared=false;}
      pendingDraft=null;restore.hidden=true;dirty=false;
      scenarioInfo=null;scenarioBaseline=null;refreshScenarioContext();
      populateDefaults();note('');$id('editor-status').textContent='';
      draftMessage(cleared?'Ronda nueva.':'Ronda nueva. No se pudo borrar el borrador guardado.');
    });
    reset.disabled=false;
  }
  function note(message, path) {
    const error=$id('editor-error');
    const form=$id('custom-form');
    for(const field of form.querySelectorAll('[aria-invalid="true"]')){
      field.removeAttribute('aria-invalid');
      field.removeAttribute('aria-errormessage');
    }
    error.textContent=message||'';
    error.hidden=!message;
    if(!message) return;
    const field=path ? [...form.querySelectorAll('[data-path]')].find(el=>el.dataset.path===path) : null;
    if(field){
      window.dispatchEvent(new CustomEvent('editor-reveal-field',{detail:field}));
      reveal(field);
      field.setAttribute('aria-invalid','true');
      field.setAttribute('aria-errormessage','editor-error');
      field.focus();
    } else {
      error.focus();
    }
  }
  function reveal(node){
    if(node.closest('[data-package-row][hidden]'))clearPackageFilters();
    for(let current=node.parentElement;current;current=current.parentElement){
      if(current.tagName==='DETAILS') current.open=true;
    }
  }
  function blankDate(which, fallback) {
    return value(which) || fallback;
  }
  function unique(prefix, records) {
    // Acortar el prefijo deja espacio incluso si el identificador de origen ocupa todo su límite.
    const base=prefix.slice(0,Math.max(1,maxId-8));
    const taken=new Set(records.map(record=>record.data.id.trim()));
    let count=1;
    while(taken.has(base+'-'+String(count).padStart(2,'0'))) count++;
    return base+'-'+String(count).padStart(2,'0');
  }
  function action(text, name, label) {
    const button=create('button','record-action',text);
    button.type='button';
    button.dataset.action=name;
    if(label) button.setAttribute('aria-label',label);
    return button;
  }
  function stopChoices() {
    return [['','Elige una parada'],...stops.map((row,i)=>[row.key, row.data.id.trim() || 'Parada sin identificador ('+(i+1)+')'])];
  }
  function addStop(initial=false) {
    if(stops.length>=maxStops) return;
    const key=String(nextKey++);
    stops.push({key,data:{id:unique('Parada',stops),
      arrival:blankDate('round-end',''),opening_seconds:'60'}});
    renderRows(key);
    if(!initial) focusRow(key);
  }
  function addPackage(initial=false) {
    if(packages.length>=maxPackages) return;
    const key=String(nextKey++);
    packages.push({key,data:{
      id:unique('Pedido',packages),'size.length':'30','size.width':'25','size.height':'25',mass_kg:'4',priority:'1',
      stop_id:stops[0]?.key || '',window_start:blankDate('round-departure',''),
      window_end:blankDate('round-end',''),initial_c:'-20',min_c:'-24',max_c:'-15',
    }});
    appendPackageRow(packages.at(-1));
    if(!initial) focusRow(key);
  }
  function focusRow(key) {
    const target=document.querySelector('[data-row-key="'+key+'"] [data-field="id"]');
    target?.focus();
  }
  function formatSummary(row,kind){
    const d=row.data;
    if(kind==='stop') return localText(d.arrival)+' · '+d.opening_seconds+' s';
    const linked=stops.find(stop=>stop.key===d.stop_id)?.data.id || 'Sin parada';
    return linked+' · '+d.mass_kg+' kg · prioridad '+d.priority;
  }
  function renderRecord(row,index,kind,open){
    const details=create('details','editor-record '+(kind==='stop'?'stop-record':'package-record'));
    details.dataset.rowKey=row.key;
    if(kind==='stop') details.dataset.stopRow='';
    else details.dataset.packageRow='';
    details.open=open;
    const summary=create('summary','record-summary');
    summary.append(create('span','record-index',String(index+1).padStart(2,'0')),
      create('strong','record-name',row.data.id || (kind==='stop'?'Parada sin identificador':'Pedido sin identificador')),
      create('span','record-meta',formatSummary(row,kind)));
    details.append(summary);
    const body=create('div','record-body');
    const grid=create('div','editor-grid');
    const fields=kind==='stop'?stopFields:packageFields;
    for(const [field,label,type,min] of fields){
      const wrapper=create('label','',label);
      const input=create(type==='select'?'select':'input');
      if(type==='select') choices(input,stopChoices(),row.data.stop_id);
      else {
        input.type=type;
        input.value=row.data[field];
        if(type==='text') input.maxLength=maxId;
        if(type==='datetime-local') input.step='1';
        if(type==='number'){
          input.step='any';
          if(min!==undefined) input.min=min;
        }
      }
      input.required=true;
      input.dataset.field=field;
      input.dataset.path='round.'+(kind==='stop'?'stops':'packages')+'.'+index+'.'+field;
      wrapper.append(input);
      if(type==='datetime-local') appendOffsetChoice(wrapper,field,row,input);
      grid.append(wrapper);
    }
    const actions=create('div','editor-actions');
    if(kind==='stop'){
      const up=action('↑ Subir','up','Subir en la secuencia');
      const down=action('↓ Bajar','down','Bajar en la secuencia');
      up.disabled=index===0;
      down.disabled=index===stops.length-1;
      actions.append(up,down);
    } else {
      const duplicate=action('Duplicar pedido','duplicate');
      duplicate.disabled=packages.length>=maxPackages;
      actions.append(duplicate);
    }
    const remove=action(kind==='stop'?'Quitar parada':'Quitar pedido','remove');
    remove.disabled=(kind==='stop'?stops:packages).length<=1;
    actions.append(remove);
    body.append(grid,actions);
    details.append(body);
    return details;
  }
  function filterText(text) {
    return text.normalize('NFD').replace(/\p{M}/gu,'').trim().toLowerCase();
  }
  function clearPackageFilters(){
    $id('package-search').value='';
    $id('package-stop-filter').value='';
    applyPackageFilters();
  }
  function refreshPackageFilterOptions(){
    const select=$id('package-stop-filter'),previous=select.value;
    choices(select,[['','Todas las paradas'],['unassigned','Sin parada'],...stopChoices().slice(1)],
      previous==='unassigned'||stops.some(stop=>stop.key===previous)?previous:'');
    if(packages.length<packageFilterThreshold)clearPackageFilters();else applyPackageFilters();
  }
  function applyPackageFilters(){
    const rows=$id('package-rows').children;
    const query=filterText(value('package-search')), stop=value('package-stop-filter');
    let visible=0;
    for(let i=0;i<rows.length;i++){
      const data=packages[i].data;
      const match=(!query||filterText(data.id).includes(query)) && (!stop||data.stop_id===(stop==='unassigned'?'':stop));
      rows[i].hidden=!match;
      if(match)visible++;
    }
    const active=!!(query||stop);
    $id('package-filters').hidden=packages.length<packageFilterThreshold;
    $id('clear-package-filters').hidden=!active;
    const result=$id('package-matches');
    const message=!active?'':visible?`${visible} de ${packages.length} pedidos`:'Ningún pedido coincide.';
    if(result.textContent!==message)result.textContent=message;
  }
  function appendPackageRow(row){
    const box=renderRecord(row,packages.length-1,'package',true),list=$id('package-rows');
    list.append(box);
    if(packages.length===2)list.firstElementChild.querySelector('[data-action="remove"]').disabled=false;
    if(packages.length===maxPackages)
      list.querySelectorAll('[data-action="duplicate"]').forEach(button=>button.disabled=true);
    $id('package-count').textContent=packages.length;
    $id('add-package').disabled=packages.length>=maxPackages;
    applyPackageFilters();
    if(box.hidden) clearPackageFilters(); // Si no coincide, revelar el pedido recién creado.
    refreshSummary();
  }
  function renderRows(focusKey) {
    const open=new Set([...document.querySelectorAll('.editor-record[open]')].map(d=>d.dataset.rowKey));
    const rerender=(id,items,kind)=>{
      const content=document.createDocumentFragment();
      items.forEach((row,i)=>content.append(renderRecord(row,i,kind,open.has(row.key)||row.key===focusKey)));
      $id(id).replaceChildren(content);
    };
    rerender('stop-rows',stops,'stop');
    rerender('package-rows',packages,'package');
    $id('stop-count').textContent=stops.length;
    $id('package-count').textContent=packages.length;
    $id('add-stop').disabled=stops.length>=maxStops;
    $id('add-package').disabled=packages.length>=maxPackages;
    refreshPackageFilterOptions();
    refreshSummary();
  }
  function onRowInput(event,kind) {
    const el=event.target;
    if(el.closest('details')==null) return;
    const box=el.closest('details');
    const records=kind==='stop'?stops:packages;
    const index=records.findIndex(r=>r.key===box.dataset.rowKey);
    if(index<0) return;
    const row=records[index];
    if(el.dataset.timeOffsetFor){row.data[el.dataset.timeOffsetFor+'_offset']=el.value;return;}
    if(!el.dataset.field) return;
    if(el.type==='datetime-local'&&row.data[el.dataset.field]!==el.value) row.data[el.dataset.field+'_offset']='';
    row.data[el.dataset.field]=el.value;
    if(el.type==='datetime-local'){
      const field=el.dataset.field,wrap=el.closest('label');
      wrap.querySelector('.time-offset-label')?.remove();
      wrap.querySelector('.time-issue')?.remove();
      appendOffsetChoice(wrap,field,row,el);
    }
    box.querySelector('.record-name').textContent=row.data.id || (kind==='stop'?'Parada sin identificador':'Pedido sin identificador');
    box.querySelector('.record-meta').textContent=formatSummary(row,kind);
    if(kind==='stop'&&el.dataset.field==='id'){
      $id('package-rows').querySelectorAll('details').forEach((other,i)=>{
        choices(other.querySelector('[data-field="stop_id"]'),stopChoices(),packages[i].data.stop_id);
        other.querySelector('.record-meta').textContent=formatSummary(packages[i],'package');
      });
      refreshPackageFilterOptions();
    }
    if(kind==='package'&&['id','stop_id'].includes(el.dataset.field)&&event.type==='change'){
      applyPackageFilters();
      if(box.hidden)$id('package-search').focus();
    }
  }
  function onRecordAction(event,kind) {
    const button=event.target.closest('[data-action]');
    if(!button) return;
    const box=button.closest('details');
    const records=kind==='stop'?stops:packages;
    const index=records.findIndex(r=>r.key===box.dataset.rowKey);
    if(index<0) return;
    const {action:name}=button.dataset;
    if(name==='remove'&&records.length>1){
      const [removed]=records.splice(index,1);
      if(kind==='stop') {
        const affected=packages.filter(p=>p.data.stop_id===removed.key);
        affected.forEach(p=>p.data.stop_id='');
        if(affected.length) $id('editor-status').textContent='Parada retirada. Vuelve a asignar '+affected.length+' pedido(s).';
      }
      renderRows();
      $id(kind==='stop'?'add-stop':'add-package').focus();
    } else if(name==='duplicate' && kind==='package' && packages.length<maxPackages){
      const orig=records[index];
      const copy={key:String(nextKey++),data:{...orig.data,id:unique(orig.data.id.trim()||'Pedido',records)}};
      records.push(copy);
      appendPackageRow(copy);
      focusRow(copy.key);
      $id('editor-status').textContent=`Pedido duplicado: ${copy.data.id}. Total: ${records.length}.`;
    } else if(name==='up'||name==='down'){
      const dest=index+(name==='up'?-1:1);
      if(dest<0||dest>=records.length) return;
      const [record]=records.splice(index,1);
      records.splice(dest,0,record);
      renderRows(record.key);
      document.querySelector('[data-row-key="'+record.key+'"] summary')?.focus();
    }
  }
  function refreshSummary() {
    const profile=selectedClimate(), departure=value('round-departure'), end=value('round-end');
    const dates=profile?.downloaded && departure && end ? ` · ${localText(departure)} → ${localText(end)}` : '';
    $id('round-summary').textContent=`${profile?.locality||'Sin capital'}${dates} · ${stops.length} parada${stops.length===1?'':'s'} · ${packages.length} pedido${packages.length===1?'':'s'}.`;
    $id('execute-availability').hidden=!!profile?.downloaded;
  }
  function refreshCoverage() {
    refreshSummary();
    const profile=selectedClimate();
    if(!profile?.downloaded) return;
    const start=localStamp(profile.period_start,profile.timezone),end=localStamp(profile.period_end,profile.timezone);
    $id('round-coverage').textContent=`${localText(start)} a ${localText(end)} (hora local).`;
  }
  function browserValidate(action) {
    note('');
    if(!selectedClimate()?.downloaded){window.dispatchEvent(new CustomEvent('editor-reveal-field',{detail:$id('round-climate')})); $id('round-climate').focus(); $id('climate-status').textContent='No hay un perfil local para esta capital. Elige una capital disponible.';return null;}
    const invalid=[...$id('custom-form').elements].find(field=>field.willValidate && !field.validity.valid);
    if(invalid){window.dispatchEvent(new CustomEvent('editor-reveal-field',{detail:invalid})); reveal(invalid); invalid.reportValidity(); return null;}
    const request={
      round:{
        departure:requestTime(value('round-departure'),value('departure-offset')),end:requestTime(value('round-end'),value('end-offset')),
        vehicle:{
          space:{length:number('vehicle-length'),width:number('vehicle-width'),height:number('vehicle-height')},
          max_loaded_mass_kg:number('vehicle-mass'),coolant_available_kg:number('vehicle-coolant'),
        },
        stops:stops.map(({data})=>({id:data.id.trim(),arrival:requestTime(data.arrival,data.arrival_offset),opening_seconds:Number(data.opening_seconds)})),
        packages:packages.map(({data})=>({
          id:data.id.trim(), size:{length:Number(data['size.length']),width:Number(data['size.width']),height:Number(data['size.height'])},
          mass_kg:Number(data.mass_kg),priority:Number(data.priority),
          stop_id:stops.find(stop=>stop.key===data.stop_id)?.data.id.trim()||'',
          window_start:requestTime(data.window_start,data.window_start_offset),window_end:requestTime(data.window_end,data.window_end_offset),
          initial_c:Number(data.initial_c),min_c:Number(data.min_c),max_c:Number(data.max_c),
        })),
      },
      climate:value('round-climate'),refrigerant:value('round-refrigerant'),
      fitness:{
        completeness_weight:number('weight-completeness'),cost_weight:number('weight-cost'),mass_weight:number('weight-mass'),
        mass_reference_kg:number('reference-mass'),cost_reference_mxn:number('reference-cost'),
      },
      algorithm_variant:value('custom-algorithm-variant')||'classic',
      packing_policy:value('custom-packing-policy')||'preference_genes',
      capacity_model:value('custom-capacity-model')||'fixed',
      seed:number('custom-seed'),population:number('custom-population'),budget:number('custom-budget'),action,
    };
    return request;
  }
  function sourceCell(property) {
    const td=create('td');
    td.textContent=property.nature==='sourced'?'Ficha técnica':'Supuesto del modelo';
    if(property.source){
      const match=String(property.source).match(/https?:\/\/[^\s]+/u);
      if(match){
        const a=create('a','catalog-source',property.nature==='sourced'?'Ver ficha ↗':'Ver referencia ↗');
        a.href=match[0];
        a.target='_blank';
        a.rel='noopener noreferrer';
        td.append(' ',a);
        if(property.source!==match[0]) td.append(create('small','catalog-source-note',property.source.replace(match[0],'').trim()));
      } else td.append(create('small','catalog-source-note',property.source));
    }
    if(property.note) td.append(create('small','catalog-source-note',property.note));
    return td;
  }
  function showCatalog(data) {
    const target=$id('catalog-content');
    target.replaceChildren();
    const labels={conductivity:'Conductividad',density:'Densidad',cost:'Costo equivalente',min_thickness:'Espesor mínimo',max_thickness:'Espesor máximo',
      capacity:'Capacidad térmica efectiva',setpoint:'Temperatura de referencia',mass:'Masa'};
    for(const [kind,title] of [['materials','Aislantes'],['refrigerants','Refrigerantes'],['components','Componentes']]){
      const entries=Object.entries(data[kind]||{});
      if(!entries.length) continue;
      const section=create('section','catalog-section');
      section.append(create('h3','catalog-section-title',title+' · '+entries.length));
      const grid=create('div','catalog-grid');
      for(const [id,item] of entries){
        const card=create('article','card catalog-card');
        card.append(create('h4','',item.label));
        const properties=Object.entries(item.values);
        const allAssumed=properties.every(([,property])=>property.nature!=='sourced'&&!property.source&&!property.note);
        if(allAssumed) card.append(create('p','muted','Todos los valores son supuestos del modelo.'));
        const table=create('table','catalog-table');
        const heading=table.createTHead().insertRow();
        for(const text of allAssumed?['Propiedad','Valor']:['Propiedad','Valor','Procedencia']){
          const th=create('th','',text);
          th.scope='col';
          heading.append(th);
        }
        const rows=table.createTBody();
        for(const [key,entry] of properties){
          const row=rows.insertRow();
          row.insertCell().textContent=labels[key]||key;
          row.insertCell().textContent=esNumber.format(entry.value)+' '+({degC:'°C','kg/m3':'kg/m³','MXN/m3':'MXN/m³'}[entry.unit]||entry.unit);
          if(!allAssumed) row.append(sourceCell(entry));
        }
        const wrap=create('div','table-wrap');
        wrap.append(table);
        const info=create('details','compact-disclosure');
        info.append(create('summary','','Identificador técnico'),create('code','catalog-id',id));
        card.append(wrap,info);
        grid.append(card);
      }
      section.append(grid);
      target.append(section);
    }
  }
  function init(opts,data,submit) {
    config=opts;
    climates=opts.custom_climates||[];
    catalog=data;
    if(!climates.length||!Object.keys(catalog.refrigerants||{}).length) throw new Error('Faltan los perfiles y el catálogo de la ronda personalizada.');
    maxPackages=config.custom_limits?.max_packages||maxPackages;
    maxStops=config.custom_limits?.max_stops||maxStops;
    maxId=config.custom_limits?.max_id_length||maxId;
    choices($id('round-climate'),climates.map(profile=>[profile.id,`${profile.locality||profile.label}${profile.downloaded?'':' · sin perfil local'}`]),climates.find(profile=>profile.downloaded)?.id||climates[0].id);
    if(!value('round-climate')) $id('round-climate').selectedIndex=0;
    choices($id('round-refrigerant'),Object.entries(catalog.refrigerants).map(([id,item])=>[id,item.label]));
    const variants=(config.algorithm_variants||[['classic','Clásico · Fase 3'],['enhanced','Mejorado · SBX y diversidad'],['nsga2','Multiobjetivo NSGA-II · Pareto']]).map(v=>Array.isArray(v)?v:[v.id,v.label]);
    choices($id('custom-algorithm-variant'),variants,'classic');
    const policies=(config.packing_policies||[['preference_genes','Evolución de claves continuas (estándar)'],['bilevel','Bi-nivel voraz (prioridad y volumen determinista)']]).map(v=>Array.isArray(v)?v:[v.id,v.label]);
    choices($id('custom-packing-policy'),policies,'preference_genes');
    const capacityModels=(config.capacity_models||[['fixed','Fija · 8,000 J/K (académica original)'],['dynamic','Dinámica · función del volumen interior y paredes']]).map(v=>Array.isArray(v)?v:[v.id,v.label]);
    choices($id('custom-capacity-model'),capacityModels,'fixed');
    $id('custom-algorithm-variant').addEventListener('change',()=>{refreshVariantHint();});
    $id('custom-budget').addEventListener('input',()=>{refreshVariantHint();});
    $id('apply-enhanced-budget').addEventListener('click',()=>{
      $id('custom-budget').value=String(config?.recommended_enhanced_budget||500);
      refreshVariantHint();
      saveDraft();
    });
    populateDefaults();
    initDraft();
    $id('package-search').addEventListener('input',applyPackageFilters);
    $id('package-stop-filter').addEventListener('change',applyPackageFilters);
    $id('clear-package-filters').addEventListener('click',()=>{
      clearPackageFilters();$id('package-search').focus();
    });
    $id('round-climate').addEventListener('change',()=>{
      climateChanged(currentZone);
      currentZone=selectedClimate()?.timezone;
    });
    for(const [id,label,offset] of timeInputs) {
      $id(id).addEventListener('input',()=>{
        refreshStaticOffset(id,label,offset);
        refreshCoverage();refreshClimateMessage();
      });
    }
    for(const [id,kind] of [['stop-rows','stop'],['package-rows','package']]){
      $id(id).addEventListener('input',e=>onRowInput(e,kind));
      $id(id).addEventListener('change',e=>onRowInput(e,kind));
      $id(id).addEventListener('click',e=>{if(e.target.closest('[data-action]')){onRecordAction(e,kind);saveDraft();}});
    }
    $id('add-stop').addEventListener('click',()=>{addStop();saveDraft();});
    $id('add-package').addEventListener('click',()=>{addPackage();saveDraft();});
    $id('custom-form').addEventListener('invalid',e=>{reveal(e.target);},true);
    $id('custom-form').addEventListener('submit',event=>{
      event.preventDefault();
      const request=browserValidate(event.submitter?.value==='compare'?'compare':'genetic');
      if(request) submit(request);
    });
    $id('custom-form').addEventListener('input',e=>{
      if(e.target.getAttribute('aria-invalid')==='true') note('');
      if(e.target.id!=='round-climate'&&!e.target.closest('#package-filters')) saveDraft();
    });
    $id('custom-form').addEventListener('change',e=>{
      if(!e.target.closest('#package-filters')&&(e.target.id==='round-climate'||e.target.tagName==='SELECT'||e.target.dataset.field)) saveDraft();
    });
    $id('custom-controls').disabled=false;
    $id('editor-status').textContent='';
    showCatalog(catalog);
  }
  return {init,note,loadScenario};
})();
