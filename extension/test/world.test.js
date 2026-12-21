import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,mkdirSync,writeFileSync,appendFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {setImmediate as tick} from 'node:timers/promises';
import definition,{SoftVoiceStreamWorld} from '../src/index.js';
import {locate} from '../src/runtime.js';

test('enabled world reads new successful desktop speech once, skips old, paused and failed entries', async t=>{
  const dataDir=mkdtempSync(join(tmpdir(),'sv-test-'));
  const run='r-20260101-123456-0123';
  const file=join(dataDir,'runs',run,'toolcalls.jsonl');
  mkdirSync(join(dataDir,'runs',run),{recursive:true});
  writeFileSync(join(dataDir,'runs','index.jsonl'),JSON.stringify({run,startedAt:'2026-01-01',pid:process.pid})+'\n');
  const line=(seq,extra={})=>JSON.stringify({run,seq,tool:'pet_say',mod:'desktop-pet',args:{script:'【笑】こんにちは。'},...extra})+'\n';
  writeFileSync(file,line(1));
  let paused=false;
  const plays=[];
  const w=new SoftVoiceStreamWorld({cfg:definition.defaults(),dataDir},{
    async start(){return {gpu:'test'};},async synth(...args){plays.push(args);},close(){}
  });
  t.after(async()=>{await w.stop();rmSync(dataDir,{recursive:true,force:true});});
  await w.start({isPaused:()=>paused});
  appendFileSync(file,line(2,{failed:true})+line(3,{tool:'unrelated'})+line(4)+line(4));
  w.poll();await tick();
  paused=true; appendFileSync(file,line(5));w.poll();paused=false;w.poll();
  await tick();assert.deepEqual(plays,[['こんにちは。','auto','play']]);
});
test('no job on paused, invalid or oversized input, no idle unloading',async()=>{
  let closed=0;
  const w=new SoftVoiceStreamWorld({cfg:{...definition.defaults(),readPetSay:false}},
   {async start(){return {gpu:'test'};},close(){closed++;},synth(){assert.fail('unexpected synth');}});
  let pause=true;
  await w.start({isPaused:()=>pause});
  const job=w.tools()[0].handler;
  assert.match(await job({text:'test'}),/暂停/);pause=false;
  assert.match(await job({text:'a'.repeat(301)}),/300/);
  for(let i=0;i<500;i++)w.poll();
  assert.equal(closed,0);await w.stop();assert.equal(closed,1);
});
test('local absolute runtime required',()=>{
  for(const runtimeDir of ['.','https://invalid/','\\\\remote\\folder'])assert.throws(()=>locate({runtimeDir,device:0}));
});
