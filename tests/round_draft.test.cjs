const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const { runInNewContext } = require('node:vm');

const draft = runInNewContext(
  readFileSync(join(__dirname, '../frioporturnos/web/round-draft.js'), 'utf8') + '\nroundDraft'
);
const schema = {
  fields: ['round-climate', 'round-refrigerant', 'round-departure'], stops: ['id', 'arrival'],
  packages: ['id','priority','stop_id','window_start'], climates: ['mx-01','mx-02'],
  refrigerants: ['coolant'], maxStops: 2, maxPackages: 200,
};
const captured = {
  version: 1, fields: {'round-climate':'mx-02','round-refrigerant':'coolant','round-departure':'2020-11-01T01:00'},
  stops: [{key:'1',data:{id:'',arrival:'',arrival_offset:'-08:00'}}],
  packages: [{key:'2',data:{id:'P',priority:'',stop_id:'1',window_start:'2020-11-01T01:17',window_start_offset:'-07:00'}}],
};
function memory() {
  const data = new Map();
  return {
    getItem: key => data.get(key) ?? null,
    setItem: (key, value) => data.set(key, value),
    removeItem: key => data.delete(key),
  };
}

test('round-trip preserves incomplete fields, links and repeated-hour offsets', () => {
  const storage = memory();
  const first = draft.store(storage, schema);
  assert.equal(first.load(), null);
  first.write(captured);
  const second = draft.store(storage, schema);
  assert.equal(JSON.stringify(second.load()), JSON.stringify(captured));
  second.write(null);
  assert.equal(second.load(), null);
});

test('rejects incompatible or broken storage without coercing values', () => {
  for (const mutate of [
    x => x.version++,
    x => x.stops[0].key = '2',
    x => x.packages[0].data.stop_id = '9',
    x => x.packages[0].data.priority = 9,
    x => x.fields['round-climate'] = 'other',
    x => x.fields.unexpected = '',
  ]) {
    const copy = structuredClone(captured);
    mutate(copy);
    assert.throws(() => draft.decode(JSON.stringify(copy), schema), /inválido o incompatible/);
  }
  assert.throws(() => draft.decode('{', schema));
});

test('does not silently overwrite a draft changed in another tab', () => {
  const storage = memory();
  const first = draft.store(storage, schema), other = draft.store(storage, schema);
  first.load(); other.load();
  first.write(captured);
  assert.throws(() => other.write(null), /otra pestaña/);
  assert.equal(JSON.stringify(first.load()), JSON.stringify(captured));
});

test('surfaces storage failures rather than claiming saved', () => {
  const failing = {getItem: () => null, setItem: () => { throw new Error('quota'); }};
  const writer = draft.store(failing, schema);
  writer.load();
  assert.throws(() => writer.write(captured), /quota/);
});
