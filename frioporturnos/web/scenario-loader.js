/* Convierte configuraciones predefinidas al borrador editable, sin alterar el motor. */
'use strict';
const scenarioLoader = (() => {
  function convert(request) {
    const {round:r,fitness:f}=request;
    const stamp=value=>{const match=/^(.*?)(Z|[+-]\d\d:\d\d)?$/.exec(value);return [match[1],match[2]||''];};
    const [departure,depOffset]=stamp(r.departure),[end,endOffset]=stamp(r.end);
    const fields={
      'round-climate':request.climate,'round-refrigerant':request.refrigerant,
      'round-departure':departure,'round-end':end,'departure-offset':depOffset,'end-offset':endOffset,
      'vehicle-length':r.vehicle.space.length,'vehicle-width':r.vehicle.space.width,'vehicle-height':r.vehicle.space.height,
      'vehicle-mass':r.vehicle.max_loaded_mass_kg,'vehicle-coolant':r.vehicle.coolant_available_kg,
      'weight-completeness':f.completeness_weight,'weight-cost':f.cost_weight,'weight-mass':f.mass_weight,
      'reference-cost':f.cost_reference_mxn,'reference-mass':f.mass_reference_kg,
      'custom-algorithm-variant':request.algorithm_variant||'classic',
      'custom-packing-policy':request.packing_policy||'preference_genes',
      'custom-capacity-model':request.capacity_model||'fixed',
      'custom-seed':request.seed,'custom-population':request.population,'custom-budget':request.budget,
    };
    for(const key of Object.keys(fields)) fields[key]=String(fields[key]);
    const stops=r.stops.map((stop,i)=>{const [arrival,offset]=stamp(stop.arrival);return {key:String(i+1),data:{
      id:stop.id,arrival,opening_seconds:String(stop.opening_seconds),arrival_offset:offset}};});
    const packages=r.packages.map((pkg,i)=>{
      const stop=stops.find(s=>s.data.id===pkg.stop_id);
      if(!stop)throw new Error('El ejemplo contiene un pedido sin parada válida');
      const [start,startOffset]=stamp(pkg.window_start),[finish,endOffset]=stamp(pkg.window_end);
      return {key:String(stops.length+i+1),data:{id:pkg.id,stop_id:stop.key,
        'size.length':String(pkg.size.length),'size.width':String(pkg.size.width),'size.height':String(pkg.size.height),
        mass_kg:String(pkg.mass_kg),priority:String(pkg.priority),window_start:start,window_start_offset:startOffset,
        window_end:finish,window_end_offset:endOffset,initial_c:String(pkg.initial_c),min_c:String(pkg.min_c),max_c:String(pkg.max_c)}};
    });
    return {version:1,fields,stops,packages};
  }
  return {convert};
})();
