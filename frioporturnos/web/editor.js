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
  const localAxis = time => time ? Date.parse(time + 'Z') : Number.NaN;
  const esNumber = new Intl.NumberFormat('es-MX',{maximumFractionDigits:8});
  let config, nextKey=1, stops=[], packages=[];
  let climates=[], catalog, maxPackages=200, maxStops=80, maxId=48;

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
      reveal(field);
      field.setAttribute('aria-invalid','true');
      field.setAttribute('aria-errormessage','editor-error');
      field.focus();
    } else {
      error.focus();
    }
  }
  function reveal(node){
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
      arrival:initial?'2025-06-16T15:00':blankDate('round-end','2025-06-16T16:00'),opening_seconds:'60'}});
    renderRows(key);
    if(!initial) focusRow(key);
  }
  function addPackage(initial=false) {
    if(packages.length>=maxPackages) return;
    const key=String(nextKey++);
    packages.push({key,data:{
      id:unique('Pedido',packages),'size.length':'30','size.width':'25','size.height':'25',mass_kg:'4',priority:'1',
      stop_id:stops[0]?.key || '',window_start:blankDate('round-departure','2025-06-16T14:00'),
      window_end:blankDate('round-end','2025-06-16T16:00'),initial_c:'-20',min_c:'-24',max_c:'-15',
    }});
    renderRows(key);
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
    const remaining=maxPackages-packages.length;
    $id('copy-count').max=Math.max(1,remaining);
    if(number('copy-count')>remaining) $id('copy-count').value=Math.max(1,remaining);
    $id('copy-count').disabled=remaining===0;
  }
  function onRowInput(event,kind) {
    const el=event.target;
    if(!el.dataset.field || el.closest('details')==null) return;
    const box=el.closest('details');
    const records=kind==='stop'?stops:packages;
    const index=records.findIndex(r=>r.key===box.dataset.rowKey);
    if(index<0) return;
    const row=records[index];
    row.data[el.dataset.field]=el.value;
    box.querySelector('.record-name').textContent=row.data.id || (kind==='stop'?'Parada sin identificador':'Pedido sin identificador');
    box.querySelector('.record-meta').textContent=formatSummary(row,kind);
    if(kind==='stop'&&el.dataset.field==='id'){
      $id('package-rows').querySelectorAll('details').forEach((other,i)=>{
        choices(other.querySelector('[data-field="stop_id"]'),stopChoices(),packages[i].data.stop_id);
        other.querySelector('.record-meta').textContent=formatSummary(packages[i],'package');
      });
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
    } else if(name==='duplicate'){
      const count=number('copy-count');
      if(!Number.isSafeInteger(count)||count<1||count>maxPackages-packages.length){
        $id('copy-count').reportValidity();
        $id('copy-count').focus();
        return;
      }
      const orig=records[index];
      for(let i=0;i<count;i++){
        records.push({key:String(nextKey++),data:{...orig.data,id:unique(orig.data.id.trim()||'Pedido',records)}});
      }
      renderRows(orig.key);
      document.querySelector('[data-row-key="'+orig.key+'"] [data-action="duplicate"]')?.focus();
      $id('editor-status').textContent=count+' copia(s) agregadas. '+records.length+' pedidos en el manifiesto.';
    } else if(name==='up'||name==='down'){
      const dest=index+(name==='up'?-1:1);
      if(dest<0||dest>=records.length) return;
      const [record]=records.splice(index,1);
      records.splice(dest,0,record);
      renderRows(record.key);
      document.querySelector('[data-row-key="'+record.key+'"] summary')?.focus();
    }
  }
  function refreshCoverage() {
    const selected=climates.find(profile=>profile.id===value('round-climate'));
    if(!selected) return;
    const start=selected.period_start.slice(0,16),end=selected.period_end.slice(0,16);
    for(const id of ['round-departure','round-end']){
      $id(id).min=start;
      $id(id).max=end;
    }
    let message='Cobertura: '+localText(start)+' → '+localText(end)+' · '+(selected.timezone||'America/Mexico_City')+'.';
    const elapsed=(localAxis(value('round-end'))-localAxis(value('round-departure')))/60000;
    if(Number.isFinite(elapsed)&&elapsed>=0) message+=' Duración: '+Math.floor(elapsed/60)+' h '+Math.round(elapsed%60)+' min.';
    $id('round-coverage').textContent=message;
  }
  function browserValidate(action) {
    note('');
    if(!$id('custom-form').reportValidity()) return null;
    const request={
      round:{
        departure:value('round-departure'),end:value('round-end'),
        vehicle:{
          space:{length:number('vehicle-length'),width:number('vehicle-width'),height:number('vehicle-height')},
          max_loaded_mass_kg:number('vehicle-mass'),coolant_available_kg:number('vehicle-coolant'),
        },
        stops:stops.map(({data})=>({id:data.id.trim(),arrival:data.arrival,opening_seconds:Number(data.opening_seconds)})),
        packages:packages.map(({data})=>({
          id:data.id.trim(), size:{length:Number(data['size.length']),width:Number(data['size.width']),height:Number(data['size.height'])},
          mass_kg:Number(data.mass_kg),priority:Number(data.priority),
          stop_id:stops.find(stop=>stop.key===data.stop_id)?.data.id.trim()||'',
          window_start:data.window_start,window_end:data.window_end,
          initial_c:Number(data.initial_c),min_c:Number(data.min_c),max_c:Number(data.max_c),
        })),
      },
      climate:value('round-climate'),refrigerant:value('round-refrigerant'),
      fitness:{
        completeness_weight:number('weight-completeness'),cost_weight:number('weight-cost'),mass_weight:number('weight-mass'),
        mass_reference_kg:number('reference-mass'),cost_reference_mxn:number('reference-cost'),
      },
      seed:number('custom-seed'),population:number('custom-population'),budget:number('custom-budget'),action,
    };
    return request;
  }
  function sourceCell(property) {
    const td=create('td');
    td.textContent=property.nature==='sourced'?'Dato de fuente':'Supuesto académico';
    if(property.source){
      const match=String(property.source).match(/https?:\/\/[^\s]+/u);
      if(match){
        const a=create('a','catalog-source','Fuente ↗');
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
        card.append(create('p','catalog-id',id),create('h4','',item.label));
        const table=create('table','catalog-table');
        const heading=table.createTHead().insertRow();
        for(const text of ['Propiedad','Valor','Procedencia']){
          const th=create('th','',text);
          th.scope='col';
          heading.append(th);
        }
        const rows=table.createTBody();
        for(const [key,entry] of Object.entries(item.values)){
          const row=rows.insertRow();
          row.insertCell().textContent=labels[key]||key;
          row.insertCell().textContent=esNumber.format(entry.value)+' '+entry.unit;
          row.append(sourceCell(entry));
        }
        const wrap=create('div','table-wrap');
        wrap.append(table);
        card.append(wrap);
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
    choices($id('round-climate'),climates.map(profile=>[profile.id,profile.locality||profile.label]),'suchiapa');
    if(!value('round-climate')) $id('round-climate').selectedIndex=0;
    choices($id('round-refrigerant'),Object.entries(catalog.refrigerants).map(([id,item])=>[id,item.label]));
    $id('round-departure').value='2025-06-16T14:00';
    $id('round-end').value='2025-06-16T16:00';
    addStop(true);
    addPackage(true);
    // Ambos registros iniciales quedan accesibles inmediatamente, sin abrir manualmente.
    document.querySelector('#stop-rows details').open=true;
    refreshCoverage();
    for(const id of ['round-climate','round-departure','round-end']){
      $id(id).addEventListener('input',refreshCoverage);
    }
    for(const [id,kind] of [['stop-rows','stop'],['package-rows','package']]){
      $id(id).addEventListener('input',e=>onRowInput(e,kind));
      $id(id).addEventListener('click',e=>onRecordAction(e,kind));
    }
    $id('add-stop').addEventListener('click',()=>addStop());
    $id('add-package').addEventListener('click',()=>addPackage());
    $id('custom-form').addEventListener('invalid',e=>{reveal(e.target);},true);
    $id('custom-form').addEventListener('submit',event=>{
      event.preventDefault();
      const request=browserValidate(event.submitter?.value==='compare'?'compare':'genetic');
      if(request) submit(request);
    });
    $id('custom-form').addEventListener('input',e=>{
      if(e.target.getAttribute('aria-invalid')==='true') note('');
    });
    $id('custom-controls').disabled=false;
    $id('editor-status').textContent='Listo para ejecutar. Fechas y resultados se conservan en hora local.';
    showCatalog(catalog);
  }
  return {init,note};
})();
