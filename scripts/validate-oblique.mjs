// Run with Node 22.13+ using node --experimental-strip-types scripts/validate-oblique.mjs
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolveOrganRelations} from '../app/organ-relations.ts';

for (const suffix of ['', '-female']) {
  const load = name => JSON.parse(readFileSync(new URL('../public/models/' + name + suffix + '.json', import.meta.url)));
  const atlas = load('atlas'), kb = load('medical-kb'), lm = load('landmarks');
  const resolve = p => {
    const meta = kb.concepts[p.conceptId];
    return resolveOrganRelations({...p, zh:p.name, en:meta?.en}, atlas, kb, lm, meta?.links);
  };
  for (const side of ['左', '右']) {
    const muscle = atlas.parts.find(p => p.name === side + '腹外斜肌');
    const result = resolve(muscle);
    assert.match(result.arterySummary, /下位肋间后动脉.*肋下动脉.*旋髂深动脉/);
    assert.match(result.nerveSummary, /T7–T11.*肋下神经.*T12/);
    assert.deepEqual(result.nerves, [], 'Never infer nearby nerves or highlight the entire T1–T11 bundle');
    const names = result.arteries.map(id => atlas.parts.find(p => p.id === id)?.name);
    assert.deepEqual(names.sort(), ['肋下动脉','腹壁上动脉','腹壁下动脉'].map(n => side+n).sort());
    for (const name of ['上斜肌','下斜肌','内侧直肌','外侧直肌','上直肌','下直肌']) {
      assert.match(resolve(atlas.parts.find(p => p.name === side + name)).arterySummary, /眼动脉/);
    }
    for (const name of ['头上斜肌','头下斜肌','股直肌']) {
      assert.doesNotMatch(resolve(atlas.parts.find(p => p.name === side + name))?.arterySummary ?? '', /眼动脉/);
    }
  }
  const both = resolveOrganRelations({id:'FMA13335', zh:'腹外斜肌'}, atlas, kb, lm);
  assert.equal(both.arteries.length, 6);
  console.log('Passed bilateral, unilateral and eye-rule checks for atlas' + suffix);
}
