/* Borrador editable, separado del formato de ejecución y de los resultados. */
'use strict';

const roundDraft = (() => {
  const key = 'frioporturnos.round-draft.v1';
  function decode(raw, schema) {
    if (!raw) return null;
    if (raw.length > 512 * 1024) throw new Error('Borrador demasiado grande');
    const doc = JSON.parse(raw);
    const strings = (obj, required, allowed = required) => obj && typeof obj === 'object' &&
      !Array.isArray(obj) && Object.keys(obj).every(k => allowed.includes(k) && typeof obj[k] === 'string' && obj[k].length <= 128) &&
      required.every(k => typeof obj[k] === 'string');
    const keys = new Set();
    const records = (rows, fields, max) => Array.isArray(rows) && rows.length > 0 && rows.length <= max &&
      rows.every(row => {
        if (!row || typeof row.key !== 'string' || !/^[1-9]\d{0,8}$/.test(row.key) || keys.has(row.key) ||
            !strings(row.data, fields, [...fields, ...['arrival','window_start','window_end'].filter(k => fields.includes(k)).map(k => k+'_offset')])) return false;
        keys.add(row.key);
        return true;
      });
    if (doc?.version !== 1 ||
        (doc.scenario !== undefined && (!doc.scenario || typeof doc.scenario.id !== 'string' ||
          !/^[a-z0-9_-]{1,64}$/.test(doc.scenario.id) || typeof doc.scenario.baseline !== 'string' ||
          doc.scenario.baseline.length > 256*1024)) || !strings(doc.fields, schema.fields) ||
        !schema.climates.includes(doc.fields['round-climate']) ||
        !schema.refrigerants.includes(doc.fields['round-refrigerant']) ||
        !records(doc.stops, schema.stops, schema.maxStops) || !records(doc.packages, schema.packages, schema.maxPackages) ||
        doc.packages.some(row => row.data.stop_id && !doc.stops.some(stop => stop.key === row.data.stop_id))) {
      throw new Error('Borrador inválido o incompatible');
    }
    return doc;
  }
  function store(storage, schema) {
    let original;
    return {
      load() {
        original = storage.getItem(key);
        return decode(original, schema);
      },
      write(doc) {
        if (storage.getItem(key) !== original) throw new Error('El borrador cambió en otra pestaña');
        const text = doc ? JSON.stringify(doc) : null;
        if (text === original) return;
        if (text) storage.setItem(key, text); else storage.removeItem(key);
        original = text;
      }
    };
  }
  return {decode, store};
})();
