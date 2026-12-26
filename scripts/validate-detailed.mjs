import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

const read = p => JSON.parse(readFileSync(new URL('../' + p, import.meta.url), 'utf8'));

const registry = read('public/models/detailed/registry.json');
assert.equal(registry.schemaVersion, '1.0.0');
assert(Array.isArray(registry.organs) && registry.organs.length > 0, 'registry must list at least one organ');

const maleAtlas = read('public/models/atlas.json');
const femaleAtlas = read('public/models/atlas-female.json');
const allPartIds = new Set([...maleAtlas.parts.map(p => p.id), ...femaleAtlas.parts.map(p => p.id)]);
const allConceptIds = new Set([...maleAtlas.concepts.map(c => c.id), ...femaleAtlas.concepts.map(c => c.id)]);

const ALLOWED_LICENSES = new Set(['CC-BY-4.0', 'CC0-1.0', 'Apache-2.0', 'BSD-3-Clause', 'MIT']);
const ALLOWED_SYSTEMS = new Set([
  'skeletal', 'muscular', 'fascia', 'arterial', 'venous', 'nervous',
  'digestive', 'respiratory', 'urinary', 'reproductive', 'lymphatic',
  'endocrine', 'integumentary', 'connective', 'sensory', 'cardiac',
  'mammary', 'brain', 'pregnancy', 'donor-muscle', 'borrowed',
]);
const ALLOWED_SIDES = new Set(['left', 'right', 'midline']);

const seenOrgans = new Set();
let grandTotalVariants = 0;
let grandTotalNodes = 0;

for (const entry of registry.organs) {
  assert(entry.id && entry.manifestUrl, 'organ entry missing id/manifestUrl');
  assert(!seenOrgans.has(entry.id), `Duplicate organ id in registry: ${entry.id}`);
  seenOrgans.add(entry.id);
  assert(ALLOWED_LICENSES.has(entry.license), `Disallowed license on registry entry ${entry.id}: ${entry.license}`);
  assert(ALLOWED_SYSTEMS.has(entry.system), `Invalid system on registry entry ${entry.id}: ${entry.system}`);

  const manifest = read('public/' + entry.manifestUrl);
  assert.equal(manifest.id, entry.id);
  assert.equal(manifest.system, entry.system, `System mismatch on ${manifest.id}`);
  assert(ALLOWED_LICENSES.has(manifest.license), `Disallowed license on manifest ${manifest.id}: ${manifest.license}`);

  for (const pid of manifest.triggerPartIds || []) {
    assert(allPartIds.has(pid), `Unknown triggerPartId ${pid} in ${manifest.id}`);
  }
  for (const cid of manifest.triggerConceptIds || []) {
    assert(allConceptIds.has(cid), `Unknown triggerConceptId ${cid} in ${manifest.id}`);
  }
  for (const [k, side] of Object.entries(manifest.defaultVariantByTrigger || {})) {
    assert(ALLOWED_SIDES.has(side), `Invalid defaultVariantByTrigger side ${side} for ${k} in ${manifest.id}`);
  }

  const groupIds = new Set((manifest.groups || []).map(g => g.id));
  assert(groupIds.size > 0, `No groups defined in ${manifest.id}`);

  const variantIds = new Set();
  for (const v of manifest.variants || []) {
    assert(!variantIds.has(v.id), `Duplicate variant ${v.id}`);
    variantIds.add(v.id);
    assert(ALLOWED_SIDES.has(v.side), `Invalid variant side ${v.side} in ${manifest.id}/${v.id}`);
    const isSubtree = manifest.mode === 'whole-body-subtree';
    if (!isSubtree) {
      assert(v.assets && v.assets.length > 0, `Variant ${v.id} missing assets`);
    }
    assert(
      Array.isArray(v.focusBounds) &&
        v.focusBounds.length === 2 &&
        v.focusBounds[0].every(Number.isFinite) &&
        v.focusBounds[1].every(Number.isFinite),
      `Invalid focusBounds in ${manifest.id}/${v.id}`,
    );
    const assetIds = new Set();
    for (const a of v.assets || []) {
      assert(!assetIds.has(a.id), `Duplicate asset ${a.id}`);
      assetIds.add(a.id);
      assert(ALLOWED_LICENSES.has(a.license), `Disallowed asset license ${a.license}`);
      assert(Array.isArray(a.urls) && a.urls.length > 0, `Asset ${a.id} missing urls`);
    }

    const nodeIds = new Set();
    const seenEnInGroup = new Set();
    for (const n of v.nodes || []) {
      assert(!nodeIds.has(n.id), `Duplicate node id ${n.id} in ${v.id}`);
      nodeIds.add(n.id);
      const enKey = `${n.groupId}::${(n.en || '').trim().toLowerCase()}`;
      assert(!seenEnInGroup.has(enKey), `Duplicate EN name in ${manifest.id}/${v.id}: ${n.en} (${n.groupId})`);
      seenEnInGroup.add(enKey);
      if (isSubtree) {
        if (n.assetId === 'supplemental') {
          assert(v.supplementalGlb && v.supplementalGlb.length > 0, `Supplemental node ${n.id} requires variant.supplementalGlb`);
        } else {
          const pNames = Array.isArray(n.nodeNames) && n.nodeNames.length > 0 ? n.nodeNames : [n.nodeName];
          for (const pn of pNames) {
            assert(allPartIds.has(pn), `Subtree node ${n.id} references unknown part ${pn}`);
          }
        }
      } else {
        assert(assetIds.has(n.assetId), `Node ${n.id} references unknown asset ${n.assetId}`);
      }
      assert(groupIds.has(n.groupId), `Node ${n.id} references unknown group ${n.groupId}`);
      assert(n.zh && n.en && (n.uberonId || n.fmaId), `Node ${n.id} missing zh/en/ontologyId`);
      assert(n.summary && n.summary.length > 0, `Node ${n.id} missing summary`);
      assert(n.triangles > 0, `Node ${n.id} has 0 triangles (must only include pickable mesh nodes)`);
    }
    if (v.atlasOverlay) {
      for (const op of v.atlasOverlay.parts || []) {
        const enKey = `${op.groupId}::${(op.en || '').trim().toLowerCase()}`;
        assert(!seenEnInGroup.has(enKey), `Duplicate overlay EN name in ${manifest.id}/${v.id}: ${op.en} (${op.groupId})`);
        seenEnInGroup.add(enKey);
        const pIds = Array.isArray(op.partIds) && op.partIds.length > 0 ? op.partIds : [op.partId];
        for (const pid of pIds) {
          assert(allPartIds.has(pid), `Overlay part ${op.id} references unknown part ${pid}`);
        }
      }
    }
    assert.equal(v.meshCount, v.nodes.length, `meshCount mismatch in ${v.id}`);
  }

  const totalNodes = manifest.variants.reduce((acc, v) => acc + v.nodes.length, 0);
  grandTotalVariants += manifest.variants.length;
  grandTotalNodes += totalNodes;

  console.log({
    organ: manifest.id,
    system: manifest.system,
    variants: manifest.variants.length,
    totalNodes,
    approxMb: entry.approxDownloadMb,
    triggers: `${(manifest.triggerPartIds || []).length}p/${(manifest.triggerConceptIds || []).length}c`,
    license: manifest.license,
  });
}

console.log(`PASS: ${registry.organs.length} organs, ${grandTotalVariants} variants, ${grandTotalNodes} total pickable mesh nodes.`);
