import assert from 'node:assert/strict';
import fs from 'node:fs';
import {canNotify, compare, download, feed, fetchNews, targetRelease} from '../app/announcements/feed.ts';
const read=p=>JSON.parse(fs.readFileSync(new URL('../'+p,import.meta.url)));
const current=feed.parse(read('public/announcements.json'));
assert.equal(read('package.json').version,current.release);
assert.equal(read('desktop/package.json').version,current.release);
assert.equal(targetRelease(current,'android'),current.release);
assert.equal(targetRelease(current,'web'),current.webRelease??current.release);
assert(compare('1.10.0','1.9.9')>0);
assert.equal(compare('1.3.1','1.3.1'),0);
assert(!canNotify('2.0.0','2.0.0',null));
assert(!canNotify('2.0.0',null,'2.0.0|200',199));
assert(canNotify('2.0.0',null,'2.0.0|200',200));
assert(canNotify('2.0.1','2.0.0','2.0.0|200',1));
for(const [os,end] of Object.entries({android:'Android.apk',win32:'Windows-x64-Setup.exe',darwin:'macOS-arm64.dmg'})){
  assert.equal(download('1.3.1',os),'https://github.com/Senki-zip/anatomy-3d-pro/releases/download/v1.3.1/Anatomy3D-Pro-v1.3.1-'+end);
}
assert.throws(()=>download('../unsafe','android'));
assert(!feed.safeParse({...current,release:'1.3.2-beta'}).success);
assert(!feed.safeParse({...current,items:[{...current.items[0],links:[{url:'javascript:void(0)',label:'invalid'}]}]}).success);
let calls=0;
globalThis.fetch=async()=>++calls===1?new Response('bad data'):Response.json(current);
assert.deepEqual(await fetchNews(targetRelease(current,'web'),'web',current.updatedAt),current);
assert.equal(calls,2);
// Stale mirror with older webRelease / updatedAt must be skipped in favor of fresh mirror
let staleCalls=0;
const stale={...current,updatedAt:'2026-12-24',webRelease:'1.4.0'};
globalThis.fetch=async()=>++staleCalls===1?Response.json(stale):Response.json(current);
assert.deepEqual(await fetchNews(targetRelease(current,'web'),'web',current.updatedAt),current);
assert.equal(staleCalls,2);
await assert.rejects(fetchNews('99.0.0'));
console.log('Feed validation, versioning, platform links, reminders and mirror fallback passed.');
