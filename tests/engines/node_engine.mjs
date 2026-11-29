// Evaluate engine-test-data style cases with Flagsmith's Node SDK engine (flagsmith-nodejs) and print one JSON
// line per case: {"case", "flags": {name: [enabled, value]}, "segments": [names]} or {"case", "error"}.
//   node tests/engines/node_engine.mjs <path to flagsmith-nodejs> <case.json>...
import { createRequire } from 'node:module';
import { readFileSync } from 'node:fs';
import path from 'node:path';

const [pkg, ...cases] = process.argv.slice(2);
const require = createRequire(import.meta.url);
const engine = require(path.join(pkg, 'build/cjs/flagsmith-engine/index.js'));

for (const file of cases) {
  const text = readFileSync(file, 'utf8').replace(/^\s*\/\/.*$/mg, '');
  const tc = JSON.parse(text);
  try {
    const r = engine.getEvaluationResult(tc.context);
    const flags = {};
    for (const [name, f] of Object.entries(r.flags)) flags[name] = [f.enabled, f.value ?? null];
    console.log(JSON.stringify({ case: path.basename(file), flags, segments: r.segments.map(s => s.name).sort() }));
  } catch (e) {
    console.log(JSON.stringify({ case: path.basename(file), error: String(e) }));
  }
}
