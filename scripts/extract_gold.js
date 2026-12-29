// Extract the collection, method and arguments from a DocSpider gold query.
//
// The gold "MQL" in DocSpider is a string of MongoDB shell, e.g.
//   db.head.aggregate([ { $match: { age: { $gt: 56 } } }, { $count: "x" } ])
//   db.singer.find({}, { Name: 1 }).sort({ Age: -1 })
//   db.Student.findOne({ LName: 'Kim' }, { city_code: 1 })
//
// Rather than regex it, this evaluates the string as JavaScript inside a vm
// sandbox whose `db` object records the calls. That way the same parser the
// shell uses decides what the query is, and anything that is not valid
// JavaScript is reported as a parse failure instead of being silently mangled.
const vm = require('vm');
const fs = require('fs');

const input = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const out = [];

function serialise(v) {
  if (v === undefined) return null;
  const tag = Object.prototype.toString.call(v);
  // Cross-realm: a literal created inside the vm has a different RegExp
  // constructor, so instanceof fails and the check has to be by tag.
  if (tag === '[object RegExp]') {
    return { $regularExpression: { pattern: v.source, options: v.flags } };
  }
  if (Array.isArray(v)) return v.map(serialise);
  if (v && typeof v === 'object') {
    // The shell writes {$regex: /pat/i}; BSON stores that as a regex value for
    // $regex plus $options, not as a nested object. Hoist it.
    if (Object.prototype.toString.call(v.$regex) === '[object RegExp]') {
      const o = {};
      for (const k of Object.keys(v)) { if (k !== '$regex') o[k] = serialise(v[k]); }
      o.$regex = v.$regex.source;
      if (v.$regex.flags) o.$options = v.$regex.flags;
      return o;
    }
    const o = {};
    for (const k of Object.keys(v)) o[k] = serialise(v[k]);
    return o;
  }
  try { return JSON.parse(JSON.stringify(v)); } catch (e) { return String(v); }
}

for (const rec of input) {
  const calls = [];
  const chain = (coll, method, args) => {
    const obj = {
      sort: (s) => { calls.push({ coll, method: 'sort', args: [s] }); return obj; },
      limit: (n) => { calls.push({ coll, method: 'limit', args: [n] }); return obj; },
      skip: (n) => { calls.push({ coll, method: 'skip', args: [n] }); return obj; },
      count: () => { calls.push({ coll, method: 'count', args: [] }); return 0; },
      toArray: () => { calls.push({ coll, method: 'toArray', args: [] }); return []; },
      pretty: () => obj,
    };
    return obj;
  };
  const makeColl = (name) => ({
    aggregate: (...a) => { calls.push({ coll: name, method: 'aggregate', args: a.map(serialise) }); return chain(name, 'aggregate', a); },
    find: (...a) => { calls.push({ coll: name, method: 'find', args: a.map(serialise) }); return chain(name, 'find', a); },
    findOne: (...a) => { calls.push({ coll: name, method: 'findOne', args: a.map(serialise) }); return null; },
    count: (...a) => { calls.push({ coll: name, method: 'count', args: a.map(serialise) }); return 0; },
    distinct: (...a) => { calls.push({ coll: name, method: 'distinct', args: a.map(serialise) }); return []; },
  });
  const db = new Proxy({}, { get: (_t, key) => makeColl(String(key)) });
  const sandbox = { db, print: () => {}, ObjectId: (x) => ({ $oid: x }), ISODate: (x) => ({ $date: x }), NumberInt: (x) => x, NumberLong: (x) => x, Date };
  let error = null;
  try {
    vm.runInNewContext(rec.query, sandbox, { timeout: 2000 });
  } catch (e) {
    error = `${e.name}: ${e.message}`;
  }
  out.push({ question_id: rec.question_id, split: rec.split, db_id: rec.db_id, error, calls });
}

fs.writeFileSync(process.argv[3], JSON.stringify(out));
const bad = out.filter((x) => x.error).length;
const none = out.filter((x) => !x.error && x.calls.length === 0).length;
console.log(`parsed ${out.length - bad - none}/${out.length}; parse errors ${bad}; no db call ${none}`);
