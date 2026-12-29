import {listDirectModels,streamDirect} from './provider-client.js';
'use strict';
const $=id=>document.getElementById(id);
const modes={chat:['Assistant','What are we working on today?'],code:['Code studio','What are we building?'],think:['Deep thinking','What should we work through?'],create:['Creative lab','What should we create?']};
let state={provider:'ollama',model:'qwen2.5:3b',mode:'chat',theme:'dark',threads:[],current:null};
try{const saved=JSON.parse(localStorage.getItem('menitue-v2')||localStorage.getItem('shivamnex-v2')||'null');if(saved)state={...state,...saved};}catch{}
if(!modes[state.mode])state.mode='chat';
let files=[], controller=null, activeCard=0, toastTimer;
let cloudMode=false, ready=false;
const sessionKeys=Object.create(null);
const providerNames={ollama:'Ollama · local',gateway:'FreeLLMAPI · local gateway',openai:'OpenAI',groq:'Groq',openrouter:'OpenRouter'};

function save(){try{localStorage.setItem('menitue-v2',JSON.stringify(state));}catch{toast('Conversation storage is full.');}}
function toast(text){$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,4200);}
function current(){return state.threads.find(t=>t.id===state.current);}
function renderMode(){document.querySelectorAll('.nav button').forEach(b=>b.classList.toggle('active',b.dataset.mode===state.mode));$('modeTitle').textContent=modes[state.mode][0];$('prompt').placeholder=modes[state.mode][1];$('think').classList.toggle('active',state.mode==='think');}
function setMode(mode){if(!modes[mode])return;state.mode=mode;renderMode();save();$('prompt').focus();}
function renderHistory(){
  const h=$('history');h.replaceChildren();
  state.threads.slice().reverse().forEach(t=>{const b=document.createElement('button');b.textContent=t.title||'New conversation';b.title=t.title||'New conversation';b.classList.toggle('active',t.id===state.current);b.onclick=()=>{if(controller)return toast('Stop this response first.');state.current=t.id;state.mode=t.mode||'chat';renderMode();renderThread();save();$('sidebar').classList.remove('open');};h.appendChild(b);});
}
function newChat(){if(controller)return toast('Stop this response first.');state.current=null;files=[];renderFiles();$('prompt').value='';renderThread();save();$('sidebar').classList.remove('open');$('prompt').focus();}
function appendMessage(m){
  const row=document.createElement('article');row.className='message '+m.role+(m.error?' error':'');
  const avatar=document.createElement('div');avatar.className='avatar';avatar.textContent=m.role==='assistant'?'✳':'●';avatar.setAttribute('aria-hidden','true');
  const main=document.createElement('div');main.className='bubble';const body=document.createElement('div');body.textContent=m.display||m.content;main.appendChild(body);
  if(m.role==='assistant'&&!m.error){
    const actions=document.createElement('div');actions.className='message-tools';
    const copy=document.createElement('button');copy.textContent='Copy';copy.onclick=async()=>{try{await navigator.clipboard.writeText(m.content);toast('Copied response.');}catch{toast('Clipboard unavailable.');}};
    const speech=document.createElement('button');speech.textContent='Read aloud';speech.onclick=()=>{if(!('speechSynthesis' in window))return toast('Speech playback unavailable.');speechSynthesis.cancel();speechSynthesis.speak(new SpeechSynthesisUtterance(m.content));};
    actions.append(copy,speech);main.appendChild(actions);
  }
  row.append(avatar,main);$('messages').appendChild(row);return body;
}
function renderThread(){
  const t=current();$('messages').replaceChildren();$('welcome').hidden=!!t?.messages.length;$('messages').hidden=!t?.messages.length;
  if(t)for(const m of t.messages)appendMessage(m);
  $('messages').scrollTop=$('messages').scrollHeight;renderHistory();
}
function renderFiles(){
  $('attachments').replaceChildren();$('attachments').hidden=!files.length;
  for(const f of files){const chip=document.createElement('div');chip.className='file-chip';chip.textContent=f.name;const b=document.createElement('button');b.textContent='×';b.setAttribute('aria-label','Remove '+f.name);b.onclick=()=>{files=files.filter(x=>x!==f);renderFiles();};chip.appendChild(b);$('attachments').appendChild(chip);}
}
async function listModels(provider, updateModal=false, key=updateModal?$('apiKey').value.trim():sessionKeys[provider]){
  if(cloudMode&&!key){if(updateModal)$('connectionMessage').textContent='Enter your provider API key, then refresh models.';if(provider===state.provider){$('statusDot').classList.remove('connected');$('statusText').textContent='API key required';}return null;}
  if(updateModal)$('connectionMessage').textContent='Checking provider…';
  try{
    let models;
    if(cloudMode)models=await listDirectModels(provider,key);
    else {const r=await fetch('api/models?provider='+encodeURIComponent(provider));const data=await r.json();if(!r.ok)throw new Error(data.error||'Provider unavailable');models=data.models;}
    if(updateModal&&$('provider').value===provider){$('modelList').replaceChildren();for(const name of models){const o=document.createElement('option');o.value=name;$('modelList').appendChild(o);}$('connectionMessage').textContent=models.length?models.length+' model(s) found. Select or enter one.':'No models found. Install a model or enter its exact ID.';}
    if(provider===state.provider){$('statusDot').classList.add('connected');$('statusText').textContent='Provider connected';}
    if(updateModal&&$('provider').value===provider&&!$('model').value&&models.length)$('model').value=models[0];return models;
  }catch(error){if(updateModal)$('connectionMessage').textContent=error.message;if(provider===state.provider){$('statusDot').classList.remove('connected');$('statusText').textContent='Provider offline';}return null;}
}
function showConnection(){
  $('provider').value=state.provider;$('model').value=state.model;$('apiKey').value=sessionKeys[state.provider]||'';if(!$('settings').open)$('settings').showModal();listModels(state.provider,true);
}
function label(){$('modelLabel').textContent=(providerNames[state.provider]||'Model')+(state.model?' · '+state.model:' · Connect');}
function theme(){document.body.classList.toggle('light',state.theme==='light');}
$('newChat').onclick=newChat;$('settingsBtn').onclick=showConnection;$('modelButton').onclick=showConnection;$('menu').onclick=()=>$('sidebar').classList.toggle('open');
$('theme').onclick=()=>{state.theme=state.theme==='light'?'dark':'light';theme();save();};
$('closeSettings').onclick=()=>{$('apiKey').value='';$('settings').close();};
$('refreshModels').onclick=()=>listModels($('provider').value,true);
$('forgetKey').onclick=()=>{delete sessionKeys[$('provider').value];$('apiKey').value='';$('connectionMessage').textContent='Key removed from this session.';if($('provider').value===state.provider){$('statusDot').classList.remove('connected');$('statusText').textContent='API key required';}};
$('provider').onchange=()=>{$('model').value=$('provider').value==='ollama'?'qwen2.5:3b':'';$('apiKey').value=sessionKeys[$('provider').value]||'';$('modelList').replaceChildren();listModels($('provider').value,true);};
$('config').onsubmit=e=>{e.preventDefault();const selected=$('provider').value, model=$('model').value.trim(), key=$('apiKey').value.trim();if(!model)return;if(cloudMode&&!key){$('connectionMessage').textContent='An API key is required for cloud chat.';return;}if(cloudMode)sessionKeys[selected]=key;if(cloudMode&&selected==='openrouter'&&!model.endsWith(':free')){$('connectionMessage').textContent='Choose an OpenRouter free model ending in :free.';return;}state.provider=selected;state.model=model;$('apiKey').value='';label();save();$('settings').close();listModels(state.provider);};
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{setMode(b.dataset.mode);$('sidebar').classList.remove('open');});
$('think').onclick=()=>setMode(state.mode==='think'?'chat':'think');
$('attach').onclick=()=>$('file').click();
$('file').onchange=async()=>{const f=$('file').files[0];if(!f)return;if(f.size>120_000||files.reduce((a,x)=>a+x.text.length,0)+f.size>240_000){toast('Choose text files totaling less than 240 KB (each max 120 KB).');$('file').value='';return;}files.push({name:f.name,text:await f.text()});renderFiles();$('file').value='';};
$('voice').onclick=()=>{const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Speech)return toast('Voice input is not supported by this browser.');try{const recognition=new Speech();recognition.lang=navigator.language||'en-IN';recognition.onresult=e=>{$('prompt').value+=e.results[0][0].transcript;$('prompt').focus();};recognition.onerror=()=>toast('Voice input unavailable.');recognition.start();toast('Listening…');}catch{toast('Voice input could not start.');}};
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();newChat();}});
$('prompt').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing){e.preventDefault();$('composer').requestSubmit();}});

$('composer').onsubmit=async e=>{
  e.preventDefault();
  if(controller){controller.abort();return;}
  if(!ready)return toast('Connecting to the workspace…');
  if(cloudMode&&(!sessionKeys[state.provider]||!state.model)){showConnection();return;}
  const text=$('prompt').value.trim();if(!text&&!files.length)return;
  let t=current();if(!t){t={id:Date.now().toString(36)+Math.random().toString(36).slice(2,7),title:(text||files[0].name).slice(0,48),mode:state.mode,messages:[]};state.threads.push(t);state.current=t.id;}
  const attached=files.map(f=>'\n\n--- Attached file: '+f.name+' ---\n'+f.text).join('');
  t.messages.push({role:'user',content:text+attached,display:text+(files.length?'\n\nAttachments: '+files.map(f=>f.name).join(', '):'')});
  $('prompt').value='';files=[];renderFiles();renderThread();save();
  const reply={role:'assistant',content:''};t.messages.push(reply);
  const out=appendMessage(reply);out.textContent='Connecting…';
  const c=new AbortController();controller=c;$('send').textContent='■';$('send').setAttribute('aria-label','Stop generating');
  let failed=false;
  try{
    const chatMessages=t.messages.slice(0,-1).filter(m=>!m.error).slice(-99).map(({role,content})=>({role,content}));
    if(cloudMode){
      await streamDirect({provider:state.provider,key:sessionKeys[state.provider],model:state.model,mode:state.mode,messages:chatMessages,signal:c.signal,onToken:token=>{reply.content+=token;out.textContent=reply.content;$('messages').scrollTop=$('messages').scrollHeight;}});
      if(!reply.content)throw new Error('The model returned no text.');
    } else {
    const r=await fetch('api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:state.provider,model:state.model,mode:state.mode,messages:chatMessages}),signal:c.signal});
    if(!r.ok){const info=await r.json().catch(()=>({}));throw new Error(info.error||'Request failed: '+r.status);}
    const reader=r.body.getReader();const decoder=new TextDecoder();let pending='';let done=false;
    function consume(line){if(!line.trim())return;const data=JSON.parse(line);if(data.error)throw new Error(data.error);if(data.token){reply.content+=data.token;out.textContent=reply.content;$('messages').scrollTop=$('messages').scrollHeight;}if(data.done)done=true;}
    while(true){const item=await reader.read();if(item.done)break;pending+=decoder.decode(item.value,{stream:true});const lines=pending.split('\n');pending=lines.pop();for(const line of lines)consume(line);}
    pending+=decoder.decode();if(pending)consume(pending);
    if(!reply.content)throw new Error('The model returned no text. Check your selected model.');
    if(!done)throw new Error('Response was interrupted.');
    }
  }catch(err){failed=true;if(err.name==='AbortError'){reply.content=reply.content||'Response stopped.';}else{reply.content=(reply.content?reply.content+'\n\n':'')+'Connection issue: '+err.message;reply.error=true;}}
  finally{if(failed&&!reply.error&&reply.content==='Response stopped.')reply.error=true;controller=null;$('send').textContent='↑';$('send').setAttribute('aria-label','Send message');save();renderThread();}
};

const ribbon=$('ribbon'), cards=[...ribbon.querySelectorAll('.flow-card')];
function turnCards(){const center=ribbon.scrollLeft+ribbon.clientWidth/2;for(const card of cards){const x=card.offsetLeft+card.offsetWidth/2-center;card.style.setProperty('--angle',Math.max(-19,Math.min(19,x/22))+'deg');}}
ribbon.addEventListener('scroll',turnCards,{passive:true});
function shiftCard(dir){activeCard=Math.max(0,Math.min(cards.length-1,activeCard+dir));cards[activeCard].scrollIntoView({behavior:'smooth',block:'nearest',inline:'center'});cards[activeCard].focus({preventScroll:true});}
$('prevCard').onclick=()=>shiftCard(-1);$('nextCard').onclick=()=>shiftCard(1);
let drag=null,moved=false;
ribbon.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse'){drag={x:e.clientX,scroll:ribbon.scrollLeft};moved=false;}});
window.addEventListener('pointermove',e=>{if(drag&&e.buttons){const dx=e.clientX-drag.x;if(Math.abs(dx)>6)moved=true;if(moved)ribbon.scrollLeft=drag.scroll-dx;}});
window.addEventListener('pointerup',()=>{drag=null;});
ribbon.addEventListener('click',e=>{if(moved){e.stopPropagation();e.preventDefault();moved=false;}},true);
$('lens').addEventListener('pointermove',e=>{const r=e.currentTarget.getBoundingClientRect();e.currentTarget.style.setProperty('--mx',e.clientX-r.left+'px');e.currentTarget.style.setProperty('--my',e.clientY-r.top+'px');});

// Original procedural 3D wire core. Canvas is purely ornamental.
const canvas=$('core'), ctx=canvas.getContext('2d');let w=0,h=0,px=0,py=0;
let reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
function resize(){const r=canvas.getBoundingClientRect(),d=Math.min(devicePixelRatio||1,2);w=r.width;h=r.height;canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);ctx.setTransform(d,0,0,d,0,0);turnCards();}
new ResizeObserver(resize).observe(canvas);resize();
canvas.addEventListener('pointermove',e=>{const r=canvas.getBoundingClientRect();px=(e.clientX-r.left-w/2)/Math.max(w,1);py=(e.clientY-r.top-h/2)/Math.max(h,1);});
canvas.addEventListener('pointerleave',()=>{px=py=0;});
function renderCore(ms){
  if(w&&h){
    ctx.clearRect(0,0,w,h);
    const t=reduced?0:ms*.00045, ox=w/2,oy=h*.51, radius=Math.min(w*.24,h*.39);
    const light=state.theme==='light';
    const halo=ctx.createRadialGradient(ox,oy,0,ox,oy,radius*2.2);halo.addColorStop(0,light?'#4d907d20':'#7de7c43d');halo.addColorStop(1,'transparent');ctx.fillStyle=halo;ctx.fillRect(0,0,w,h);
    function point(a,b){
      const rr=radius*(1+.09*Math.sin(a*5+b*3+t*3));
      let x=rr*Math.cos(a)*Math.sin(b),y=rr*Math.cos(b),z=rr*Math.sin(a)*Math.sin(b);
      const A=t+px*.85,B=-.30+py*.75;
      const nx=x*Math.cos(A)+z*Math.sin(A),nz=-x*Math.sin(A)+z*Math.cos(A);
      const ny=y*Math.cos(B)-nz*Math.sin(B),zz=y*Math.sin(B)+nz*Math.cos(B);
      const p=420/(420-zz);return[ox+nx*p,oy+ny*p,zz];
    }
    for(let k=0;k<19;k++){const a=k*Math.PI*2/19;ctx.beginPath();for(let j=0;j<=48;j++){const b=j*Math.PI/48;const p=point(a,b);j?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]);}ctx.strokeStyle=light?'rgba(37,122,98,.35)':'rgba(163,249,219,.36)';ctx.lineWidth=.8;ctx.stroke();}
    for(let k=1;k<13;k++){const b=k*Math.PI/13;ctx.beginPath();for(let j=0;j<=72;j++){const a=j*Math.PI*2/72;const p=point(a,b);j?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]);}ctx.strokeStyle=light?'rgba(42,90,146,.30)':'rgba(115,170,255,.30)';ctx.stroke();}
    for(let k=0;k<3;k++){ctx.save();ctx.translate(ox,oy);ctx.rotate(t*.18+k*Math.PI/3);ctx.beginPath();ctx.ellipse(0,0,radius*1.52,radius*.41,0,0,Math.PI*2);ctx.strokeStyle=light?'#2d7d6755':'#c4ffde40';ctx.lineWidth=.9;ctx.stroke();const a=t*2+k*2;ctx.fillStyle=light?'#176851':'#b8f9df';ctx.shadowColor=ctx.fillStyle;ctx.shadowBlur=15;ctx.beginPath();ctx.arc(Math.cos(a)*radius*1.52,Math.sin(a)*radius*.41,2.7,0,Math.PI*2);ctx.fill();ctx.restore();}
  }
  requestAnimationFrame(renderCore);
}
requestAnimationFrame(renderCore);
renderMode();renderFiles();renderThread();label();theme();
(async()=>{
  try{
    let health;
    const marker=await fetch('deployment.json',{cache:'no-store'}).catch(()=>null);
    if(marker?.ok){
      const config=await marker.json().catch(()=>null);
      if(config?.mode==='github-pages')health={providers:['groq','openrouter'],cloud:true};
    }
    if(!health){const response=await fetch('api/health');if(!response.ok)throw new Error('Server unavailable');health=await response.json();}
    cloudMode=Boolean(health.cloud);
    $('provider').replaceChildren();
    for(const id of health.providers){const option=document.createElement('option');option.value=id;option.textContent=providerNames[id]||id;$('provider').appendChild(option);}
    if(!health.providers.includes(state.provider)){state.provider=health.providers[0];state.model=cloudMode?'':'qwen2.5:3b';}
    $('keyLabel').hidden=!cloudMode;$('forgetKey').hidden=!cloudMode;
    $('apiKey').required=cloudMode;
    if(cloudMode){
      $('connectionIntro').textContent='Connect your own Groq or OpenRouter API key to chat. Menitue is hosted on GitHub Pages.';
      $('keyNote').textContent='Your API key stays in this page session and is sent directly to your selected provider over HTTPS. Never use a shared or unrestricted key. OpenRouter lists free models; Groq usage depends on your account limits. Refreshing the page forgets the key.';
      $('model').placeholder='Select a model after refreshing';
    }
    ready=true;label();save();listModels(state.provider);
  }catch{$('statusText').textContent='Server unavailable';toast('Could not connect to Menitue server.');}
})();
