import {test} from 'node:test';
import assert from 'node:assert/strict';
import {listDirectModels,streamDirect} from '../public/provider-client.js';

test('GitHub Pages browser adapter uses fixed provider URL, lists free models and streams SSE',async()=>{
 const key='test-key-not-a-real-credential';
 const list=await listDirectModels('openrouter',key,async(url,opts)=>{
   assert.equal(url,'https://openrouter.ai/api/v1/models');assert.equal(opts.headers.Authorization,'Bearer '+key);
   return new Response(JSON.stringify({data:[{id:'sample:free'},{id:'paid-model'}]}));
 });
 assert.deepEqual(list,['sample:free']);
 let result='';
 await streamDirect({provider:'openrouter',key,model:'sample:free',mode:'chat',messages:[{role:'user',content:'hello'}],onToken:t=>result+=t},async(url,opts)=>{
   assert.equal(url,'https://openrouter.ai/api/v1/chat/completions');assert.equal(opts.redirect,'error');
   assert.equal(JSON.parse(opts.body).stream,true);
   return new Response('data: {"choices":[{"delta":{"content":"Hello "}}]}\n\ndata: {"choices":[{"delta":{"content":"world"}}]}\n\ndata: [DONE]\n\n');
 });
 assert.equal(result,'Hello world');
 await assert.rejects(()=>listDirectModels('arbitrary-host',key),/Unsupported/);
 await assert.rejects(()=>streamDirect({provider:'openrouter',key,model:'paid-model',messages:[]}),/:free/);
});
