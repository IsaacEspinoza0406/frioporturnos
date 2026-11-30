const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');
const source = readFileSync(join(__dirname,'../frioporturnos/web/app.js'),'utf8');
const api = runInNewContext(source.replace(/\ninit\(\);\s*$/,'\n')+'\n({isoPoint,isoBox})',{window:{addEventListener(){}},document:{createElementNS(ns,tag){return {tag,attrs:{},children:[],setAttribute(k,v){this.attrs[k]=v},append(x){this.children.push(x)}}}}});
test('proyección conserva desplazamientos lineales y altura',()=>{
 const origin=api.isoPoint(0,0,0), x=api.isoPoint(10,0,0), y=api.isoPoint(0,10,0), z=api.isoPoint(0,0,10);
 assert.equal(x[0],-y[0]); assert.equal(x[1],y[1]); assert.equal(z[0],origin[0]); assert.equal(z[1],-10);
});
test('paquete proyectado tiene tres caras y descripción accesible',()=>{
 const root={children:[],append(x){this.children.push(x)}};
 api.isoBox(root,10,20,30,40,50,60,'#ccc','Paquete A',false);
 const group=root.children[0]; assert.equal(group.attrs['aria-label'],'Paquete A'); assert.equal(group.children.filter(c=>c.tag==='polygon').length,3);
});
