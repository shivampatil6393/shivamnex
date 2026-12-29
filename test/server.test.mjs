import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {once} from 'node:events';

test('local app, model discovery, both streaming adapters, validation and origin guard', async()=>{
  const mock=createServer(async(req,res)=>{
    if(req.url==='/api/tags')return res.end(JSON.stringify({models:[{name:'test-model'}]}));
    if(req.url==='/v1/models')return res.end(JSON.stringify({data:[{id:'gateway-model'}]}));
    if(req.url==='/api/chat'||req.url==='/v1/chat/completions'){
      let raw='';for await(const chunk of req)raw+=chunk;
      const request=JSON.parse(raw);assert.equal(request.stream,true);assert.equal(request.messages[0].role,'system');
      if(req.url==='/api/chat')return res.end('{"message":{"content":"Hello "}}\n{"message":{"content":"world"},"done":true}\n');
      return res.end('data: {"choices":[{"delta":{"content":"Gateway OK"}}]}\n\ndata: [DONE]\n\n');
    }
    res.writeHead(404).end();
  });
  mock.listen(0,'127.0.0.1');await once(mock,'listening');
  process.env.OLLAMA_URL='http://127.0.0.1:'+mock.address().port;
  process.env.GATEWAY_URL=process.env.OLLAMA_URL+'/v1';
  const {makeServer}=await import('../server.mjs');
  const app=makeServer();app.listen(0,'127.0.0.1');await once(app,'listening');
  const base='http://127.0.0.1:'+app.address().port;
  try{
    assert.match(await (await fetch(base)).text(),/ShivamNex/);
    assert.equal((await fetch(base+'/app.js')).status,200);
    assert.equal((await fetch(base+'/style.css')).status,200);
    assert.equal((await fetch(base+'/api/health')).status,200);
    assert.deepEqual(await (await fetch(base+'/api/models?provider=ollama')).json(),{models:['test-model']});
    assert.deepEqual(await (await fetch(base+'/api/models?provider=gateway')).json(),{models:['gateway-model']});
    for(const provider of ['ollama','gateway']){
      const r=await fetch(base+'/api/chat',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({provider,model:'test-model',mode:'code',messages:[{role:'user',content:'Hello'}]})});
      assert.equal(r.status,200);
      const events=(await r.text()).trim().split('\n').map(JSON.parse);
      assert.equal(events.filter(x=>x.token).map(x=>x.token).join(''),provider==='ollama'?'Hello world':'Gateway OK');
      assert.deepEqual(events.at(-1),{done:true});
    }
    assert.equal((await fetch(base+'/api/chat',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({provider:'ollama',model:'',messages:[]})})).status,400);
    assert.equal((await fetch(base+'/api/models',{headers:{origin:'https://untrusted.example'}})).status,403);
  }finally{await Promise.all([new Promise(r=>app.close(r)),new Promise(r=>mock.close(r))]);}
});
