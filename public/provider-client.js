const endpoints = Object.freeze({
  groq: 'https://api.groq.com/openai/v1',
  openrouter: 'https://openrouter.ai/api/v1'
});
const presets = {
  chat: 'You are Menitue, a helpful and honest AI assistant.',
  code: 'You are Menitue, a careful software engineering assistant.',
  think: 'You are Menitue. Give a structured answer with concise reasoning and note uncertainties.',
  create: 'You are Menitue, a creative collaborator. Offer original, useful ideas.'
};

function base(provider) {
  if (!Object.hasOwn(endpoints, provider)) throw new Error('Unsupported direct provider.');
  return endpoints[provider];
}
function auth(key) {
  if (typeof key !== 'string' || !key.trim()) throw new Error('Enter a provider API key.');
  return { Authorization: 'Bearer ' + key.trim() };
}
function statusError(response) {
  return new Error('Provider returned HTTP ' + response.status + '. Check the API key, model access and usage limits.');
}
export async function listDirectModels(provider, key, fetcher=fetch) {
  const response = await fetcher(base(provider) + '/models', { headers:auth(key), redirect:'error', cache:'no-store', referrerPolicy:'no-referrer' });
  if (!response.ok) throw statusError(response);
  const data = await response.json();
  const models = (Array.isArray(data.data)?data.data:[]).map(item => item.id).filter(id => typeof id === 'string');
  if(provider==='openrouter') return models.filter(id=>id.endsWith(':free'));
  return models;
}
export async function streamDirect({provider,key,model,mode,messages,signal,onToken},fetcher=fetch) {
  if (provider==='openrouter'&&!model.endsWith(':free')) throw new Error('Choose an OpenRouter model with the :free suffix.');
  const response = await fetcher(base(provider)+'/chat/completions',{
    method:'POST',headers:{...auth(key),'Content-Type':'application/json'},redirect:'error',cache:'no-store',referrerPolicy:'no-referrer',signal,
    body:JSON.stringify({model,stream:true,max_tokens:2048,messages:[{role:'system',content:presets[mode]||presets.chat},...messages]})
  });
  if(!response.ok)throw statusError(response);
  if(!response.body)throw new Error('Provider returned no response stream.');
  const reader=response.body.getReader(), decoder=new TextDecoder();
  let pending='',done=false;
  function consume(raw) {
    const line=raw.trim();
    if(!line.startsWith('data:'))return;
    const value=line.slice(5).trim();
    if(value==='[DONE]'){done=true;return;}
    if(!value)return;
    let event;try{event=JSON.parse(value);}catch{return;}
    if(event.error)throw new Error('Provider streaming error. Check model access.');
    const choice=event.choices?.[0];
    if(typeof choice?.delta?.content==='string')onToken(choice.delta.content);
    if(choice?.finish_reason)done=true;
  }
  try {
    for(;;){
      const part=await reader.read();if(part.done)break;
      pending+=decoder.decode(part.value,{stream:true});
      const lines=pending.split('\n');pending=lines.pop();
      for(const line of lines)consume(line);
    }
    pending+=decoder.decode();if(pending)consume(pending);
    if(!done)throw new Error('Provider response was interrupted.');
  } finally { reader.releaseLock(); }
}
