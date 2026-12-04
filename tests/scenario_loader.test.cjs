const { test } = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { runInNewContext } = require('node:vm');
const source=readFileSync(join(__dirname,'../frioporturnos/web/scenario-loader.js'),'utf8');
const {convert}=runInNewContext(source+'\nscenarioLoader');
const request={round:{departure:'2020-11-01T01:30-08:00',end:'2020-11-01T04:00',
  vehicle:{space:{length:200,width:120,height:130},max_loaded_mass_kg:110,coolant_available_kg:10},
  stops:[{id:'A',arrival:'2020-11-01T03:00',opening_seconds:60}],
  packages:[{id:'P',stop_id:'A',size:{length:12,width:13,height:14},mass_kg:5,priority:3,
    window_start:'2020-11-01T01:30-07:00',window_end:'2020-11-01T04:00',initial_c:-20,min_c:-25,max_c:-10}]},
  climate:'mx-02',refrigerant:'PCM',fitness:{completeness_weight:1,cost_weight:.3,mass_weight:.2,
    cost_reference_mxn:10000,mass_reference_kg:110},seed:41,population:20,budget:120};
test('conversion keeps local wall times, offsets, values and stop relations',()=>{
 const copy=structuredClone(request);const d=convert(copy);
 assert.equal(d.fields['round-departure'],'2020-11-01T01:30');
 assert.equal(d.fields['departure-offset'],'-08:00');
 assert.equal(d.fields['custom-algorithm-variant'],'classic');
 assert.equal(d.fields['custom-packing-policy'],'preference_genes');
 assert.equal(d.fields['custom-capacity-model'],'fixed');
 assert.equal(d.stops[0].key,'1');
 assert.equal(d.packages[0].data.stop_id,'1');
 assert.equal(d.packages[0].data.window_start_offset,'-07:00');
 assert.equal(d.packages[0].data['size.height'],'14');
 assert.deepEqual(copy,request);
});
test('conversion preserves explicit algorithm variant, packing policy and capacity model',()=>{
 const custom=structuredClone(request);
 custom.algorithm_variant='nsga2';
 custom.packing_policy='bilevel';
 custom.capacity_model='dynamic';
 const d=convert(custom);
 assert.equal(d.fields['custom-algorithm-variant'],'nsga2');
 assert.equal(d.fields['custom-packing-policy'],'bilevel');
 assert.equal(d.fields['custom-capacity-model'],'dynamic');
});
test('invalid end date is not repaired and unknown stop is rejected',()=>{
 const copy=structuredClone(request);copy.round.end='2020-10-31T04:00';
 assert.equal(convert(copy).fields['round-end'],'2020-10-31T04:00');
 copy.round.packages[0].stop_id='missing';
 assert.throws(()=>convert(copy),/sin parada válida/);
});
