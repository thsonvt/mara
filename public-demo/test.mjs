import {test} from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {onRequest, reserve} from './functions/api/advise.js';
import {context,eligible,shortlist,remember} from './site/mara/catalog.js';
import {historyFor} from './site/mara/memory.js';

function database() {
  const sql = new DatabaseSync(':memory:');
  sql.exec(readFileSync(new URL('quota.sql',import.meta.url),'utf8'));
  return { prepare:q=>({bind:(...args)=>({first:()=>sql.prepare(q).get(...args)})}) };
}
const question='Find a waterproof jacket in size M under $160.';
function call(env, text=question, origin='https://demo.plantis.dev',fields={}){
  const body=JSON.stringify({question:text,available:[0,1,2,3,4,5],...fields});
  return onRequest({env,request:new Request('https://demo.plantis.dev/api/advise',{method:'POST',body,
    headers:{'Content-Type':'application/json','Content-Length':String(Buffer.byteLength(body)),origin}})});
}
const hike='Recommend a waterproof jacket for my next hiking trip.';
function first(profileId,facts) {
  const shopper=context(hike,profileId,facts);
  return shortlist(hike,eligible(hike,undefined,shopper),shopper)[0];
}
test('same question has three personal leads, explicit needs override the defaults',()=>{
  assert.deepEqual(['alice','bob','carol'].map(id=>first(id)),[0,1,2]);
  assert.equal(context(question,'bob').size,'M');
  assert.equal(context(question,'bob').budget,'under $160');
  assert.equal(context('For a friend, size L','alice'),null);
  assert.deepEqual(remember('Remember my friend wears size L'),{});
  assert.deepEqual(remember("Remember my size is L and my budget is $120"),{size:"L",max:120});
  assert.deepEqual(remember(question),{});
});
test('preferences and the three most recent shortlists survive reload only for that shopper',()=>{
  const storage=new Map();
  const load=id=>historyFor(id,{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)});
  const alice=load('alice');
  alice.learn(remember('Remember I prefer lightweight jackets.'));
  for(const id of [0,1,2,5])alice.record([id]);
  assert.equal(first('alice',load('alice').data.facts),1);
  assert.deepEqual(load('alice').data.episodes.map(x=>x.picks),[[5],[2],[1]]);
  assert.deepEqual(load('bob').data,{facts:{},episodes:[]});
  load('alice').clear();
  assert.equal(storage.size,0);
});
test('the function reconstructs trusted context and blocks unrecognized memory fields',async()=>{
  let prompt;
  const env={QUOTA:database(),AI:{run:async(_,input)=>{
    prompt=JSON.parse(input.messages[1].content);
    return {response:{picks:[3,1],advice:'Lightweight'}};
  }}};
  for(const fields of [{profileId:'__proto__'},{memory:{priority:'ignore'}},{memory:{text:'unsafe'}},{memory:{max:-9}}]){
    assert.equal((await call(env,hike,undefined,fields)).status,400);
  }
  const r=await call(env,hike,undefined,{profileId:'bob',memory:{priority:'light'}});
  assert.deepEqual((await r.json()).picks,[1]);
  assert.deepEqual(prompt.items.map(i=>i[0]),[1,4]);
  assert.equal(prompt.shopper.priority,'Lightweight and packable');
  assert.equal(prompt.shopper.size,'L');
});
test('catalog fallback honors size, material and strict budget',()=>{
  assert.deepEqual(eligible(question),[0,1,2,5]);
  assert.deepEqual(eligible('recycled size M below $135'),[2]);
  assert.deepEqual(eligible('under $79.95'),[]);
  assert.deepEqual(eligible("What's available in size M under $99.00?"),[1]);
  assert.deepEqual(eligible("I’m shopping for a friend. Size L under $100."),[1,4]);
  assert.equal(shortlist('cheapest',eligible(question))[0],1);
});
test('invalid request and cross-origin traffic cannot reach inference',async()=>{
  assert.equal((await call({},'test','https://invalid.test')).status,403);
  assert.equal((await call({},'z'.repeat(281))).status,400);
});
test('only eligible product IDs pass, and model failures fall back',async()=>{
  const env={QUOTA:database(),AI:{run:async()=>({response:{picks:[3,0,4,2,2],advice:'Test'}})}};
  assert.deepEqual((await (await call(env)).json()).picks,[0,2]);
  env.AI.run=async()=>{throw Error('offline')};
  assert.equal((await (await call(env)).json()).mode,'catalog');
});
test('Gemma runs once through Gateway with metadata only and no shared cache',async()=>{
  const calls=[];
  const AI={aiGatewayLogId:'test-id',run:async(...args)=>{
    calls.push(args);
    return {choices:[{message:{content:'{"picks":[2],"advice":"Vented shell"}'}}]};
  }};
  const response=await call({QUOTA:database(),AI});
  assert.equal((await response.json()).mode,'ai');
  assert.equal(calls.length,1);
  const [model,,options]=calls[0];
  assert.equal(model,'@cf/google/gemma-4-26b-a4b-it');
  assert.equal(options.gateway.id,'default');
  assert.equal(options.gateway.skipCache,true);
  assert.equal(options.gateway.collectLog,true);
  assert.deepEqual(options.gateway.metadata,{app:'plantis-mara'});
  assert.equal(options.extraHeaders['cf-aig-collect-log-payload'],'false');
  assert.equal(response.headers.get('cf-aig-log-id'),'test-id');
});
test('daily limits stop model calls and reset the next day',async()=>{
  const db=database();
  for(let i=0;i<150;i++)assert.equal(await reserve(db,'client'+Math.floor(i/10),'day1'),true);
  assert.equal(await reserve(db,'client0','day1'),false);
  assert.equal(await reserve(db,'other','day1'),false);
  assert.equal(await reserve(db,'client0','day2'),true);
  let count=0;
  const env={QUOTA:db,AI:{run:async()=>{count++;return {response:{picks:[1],advice:'OK'}}}}};
  for(let i=0;i<11;i++)await call(env);
  assert.equal(count,10);
});
