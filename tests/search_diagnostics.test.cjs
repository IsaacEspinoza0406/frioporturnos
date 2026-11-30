const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');
const source = readFileSync(join(__dirname,'../frioporturnos/web/app.js'),'utf8');
const window = {addEventListener(){}};
const count = runInNewContext(source.replace(/\ninit\(\);\s*$/,'\n')+'\nsummarizeConstraints',{window});

test('counts each category once per invalid evaluation, not once per package',()=>{
  const hot = {type:'thermal_range', reason:'calor'}, cold = {type:'thermal_range', reason:'frio'};
  const report = {evaluation_log:[
    {valid:false,constraints:[hot,hot,cold,{type:'no_loaded_packages'}]},
    {valid:false,constraints:[hot]},
    {valid:true,constraints:[cold]},
    {valid:false,constraints:[{type:'unrecognized'}]},
  ]};
  assert.deepEqual(JSON.parse(JSON.stringify(count(report))),[
    ['hot',2],['cold',1],['no_loaded_packages',1],['other',1],
  ]);
  assert.equal(count({}).length,0);
});
