'use strict';
const $ = id => document.getElementById(id);
const csrf = document.querySelector('meta[name="csrf"]').content;
const waiting = [];
let busy = false, count = 0, completed = 0, errors = 0;
const size = b => (b / 1048576).toFixed(2) + ' MiB';

function duration(n) {
  if(n < 60) return Number(n.toFixed(2)) + ' s';
  const sec = Math.round(n);
  return Math.floor(sec/60) + ':' + String(sec%60).padStart(2,'0');
}
function health(ok) {
  $('health').className = 'row '+(ok?'ok':'off');
  $('health').lastElementChild.textContent = ok ? 'Motor activo' : 'Motor no disponible';
}
fetch('/health').then(r=>health(r.ok)).catch(()=>health(false));

function decorate() {
  const canvas=$('decor');
  const w=canvas.clientWidth, h=canvas.clientHeight;
  const dpr=window.devicePixelRatio||1;
  canvas.width=Math.round(w*dpr);
  canvas.height=Math.round(h*dpr);
  const ctx=canvas.getContext('2d');
  ctx.scale(dpr,dpr);
  const width=w*.5-(w<650?49:153);
  const mid=h*(w<650 ? .275 : .46);
  const n=Math.floor(width/5);
  for(let i=0;i<n;i++) {
    const t=i/n;
    const shape=(Math.sin(t*10.5)**6*.7+Math.sin(3*t+1.4)**4*.23+Math.cos(t*19)**8*.1);
    const a=(.08+shape)*(.36+.64*Math.sin(i*1.715)**2);
    const height=1+a*h*(w<650 ? .20 : .33);
    ctx.fillStyle='rgba(45,104,255,'+(.76*Math.sin(t*Math.PI)**1.35+.03)+')';
    const x=5*i;
    ctx.fillRect(x,mid-height,2.6,2*height);
    ctx.fillRect(w-x-3,mid-height,2.6,2*height);
  }
}
new ResizeObserver(decorate).observe($('decor'));

function wave(canvas, encoded) {
  if(!encoded) return;
  const levels=atob(encoded), h=canvas.height, w=canvas.width;
  const ctx=canvas.getContext('2d');
  const fill=ctx.createLinearGradient(0,0,w,0);
  fill.addColorStop(0,'#8abaff');fill.addColorStop(.7,'#407aff');fill.addColorStop(1,'#224ad2');
  ctx.fillStyle=fill;
  for(let i=0;i<levels.length;i++) {
    const amplitude=Math.max(1,levels.charCodeAt(i)*h/510);
    ctx.fillRect(i*2,h/2-amplitude,1.25,amplitude*2);
  }
  canvas.hidden=false;
}
function stats() {
  $('count').textContent=count;
  const parts=[];
  if(busy) parts.push('Procesando');
  if(waiting.length) parts.push(waiting.length+' en cola');
  if(completed) parts.push(completed+(completed===1?' listo':' listos'));
  if(errors) parts.push(errors+(errors===1?' error':' errores'));
  $('logState').textContent=parts.join(' · ');
}
function makeRow(file) {
  const row=$('entry').content.firstElementChild.cloneNode(true);
  const el=name=>row.querySelector('.'+name);
  $('empty').hidden=true;
  $('list').prepend(row);
  const now=new Date(), clock=row.querySelector('time');
  clock.dateTime=now.toISOString();
  clock.textContent=now.toLocaleTimeString('es-DO',{hour12:false});
  el('name').textContent=el('name').title=file.name;
  el('size').textContent=size(file.size);
  el('state').textContent='En cola';
  count++;
  return {file,row,el,mode:currentMode(),options:currentMode()==="custom"?settings():null};
}
function fail(job, text) {
  const {row,el}=job;
  errors++;
  row.classList.add('failed');
  el('error').textContent=text;
  el('error').hidden=false;
  el('state').textContent='Error';
}
function enqueue(files) {
  for(const f of files) {
    const job=makeRow(f);
    if(!f.size || f.size>50*1048576) fail(job,'Elige un archivo de hasta 50 MiB que contenga audio.');
    else {
      lastFile=f;
      $('last').textContent=f.name;
      $('retry').hidden=false;
      waiting.push(job);
    }
  }
  stats();
  drain();
}
function tag(target,label,value) {
  const span=document.createElement('span'), strong=document.createElement('b');
  strong.textContent=value;
  span.append(label+' ',strong);
  target.append(span);
}
function offer(entry, key, file) {
  const link=entry.el(key);
  // Cada enlace local vive hasta que el navegador libera esta pestaña.
  link.href=URL.createObjectURL(file);
  link.download=file.name;
  link.title=file.name+' · '+size(file.size);
}
async function convert(job) {
  const {file,row,el}=job;
  el('state').textContent='Procesando';
  el('loading').hidden=false;
  const form=new FormData();form.append('mode',job.mode);if(job.options)for(const [k,v] of Object.entries(job.options))form.append(k,v);
  // Congelar el contenido elegido para que la petición use esa versión del archivo.
  form.append('audio',new Blob([await file.arrayBuffer()], {type:file.type}),file.name);
  let r;
  try {
    r=await fetch('/api/convert',{method:'POST',body:form,headers:{'X-Nox-CSRF':csrf}});
  } catch {
    health(false);
    throw Error('Se perdió la conexión con Mamoi Bypass. Comprueba el servidor y vuelve a subir la pista.');
  }
  if(!r.ok) {
    const message=(await r.json().catch(()=>({}))).error;
    throw Error(message || (r.status===413?'La pista supera el límite de carga.':'No se pudo convertir la pista.'));
  }
  const get=k=>r.headers.get('X-'+k);
  const stem=get('Audio-Stem');
  if(!/^bypass_[0-9]{10,}_[a-z0-9]{6}$/.test(stem)) throw Error('Nombre de salida incorrecto.');
  const files=await r.formData();
  for(const type of ['wav','ogg']) {
    const part=files.get(type);
    if(!part?.size || part.name!==stem+'.'+type || part.type!=='audio/'+type) {
      throw Error('No se recibió el audio completo. Vuelve a subir el archivo.');
    }
  }
  health(true);
  wave(el('wave'),get('Wave'));
  const info=el('data');
  tag(info,'Modo',modes[job.mode][0]);
  tag(info,'Velocidad',get('Tempo')+'×');
  tag(info,'Tono',get('Pitch')+' st');
  tag(info,'Ganancia',get('Gain').replace('-','−')+' dB');
  tag(info,'Limitador',get('Limiter')==='on'?'Activo':'Inactivo');
  tag(info,'OGG',get('Quality')+' kb/s');
  if(job.options){
    const q=job.options;
    tag(info,'EQ', [q.bass,q.mid,q.treble].join(' / ')+' dB');
    if(q.limit)tag(info,'Techo',q.ceiling+' dB');
    tag(info,'Vínculo',q.link?'Sí':'No');
  }
  tag(info,'Duración',duration(+get('Seconds-In'))+' → '+duration(+get('Seconds-Out')));
  el('outname').textContent=stem;
  el('out').querySelector('small').textContent='WAV '+size(files.get('wav').size)+' · OGG '+size(files.get('ogg').size);
  offer(job,'wav',files.get('wav'));
  offer(job,'ogg',files.get('ogg'));
  const speed=el('roblox');
  speed.querySelector('b').textContent=(1/Number(get('Tempo'))).toFixed(4);
  el('listen').src=el('wav').href;el('listen').hidden=false;
  speed.hidden=job.mode!=='fast' && !job.options?.link;info.hidden=el('save').hidden=false;
  row.classList.add('ready');
  el('state').textContent='Listo';
  completed++;
}
async function drain() {
  if(busy) return;
  busy=true;
  while(waiting.length) {
    const job=waiting.shift();
    stats();
    try { await convert(job); }
    catch(e) { fail(job,e.message || 'No se pudo procesar este archivo.'); }
    finally { job.el('loading').hidden=true; }
  }
  busy=false;
  stats();
}
$('file').onchange=e=>{
  enqueue(Array.from(e.target.files));
  e.target.value='';
};
for(const name of ['dragover','dragleave','drop']) {
  $('drop').addEventListener(name,e=>{
    e.preventDefault();
    $('drop').classList.toggle('over',name==='dragover');
    if(name==='drop') enqueue(Array.from(e.dataTransfer.files));
  });
}
for(const event of ['dragover','drop']) window.addEventListener(event,e=>e.preventDefault());

const modes={
 normal:['Sin efecto','Conserva la velocidad y el tono del archivo que subas.','1×','0 st','0 dB','Inactivo'],
 custom:["Personalizado","Ajusta la mezcla y sube tu audio. Puedes volver a procesar la última pista."],
 restore:['Quitar 2.3×','Usa este modo si ya aceleraste el audio a 2.3× y quieres recuperar su ritmo y tono.','0.4348×','−14.42 st','0 dB','Inactivo'],
 fast:['Aplicar 2.3×','Acelera la pista y sube el tono como en la versión anterior.','2.3×','+14.42 st','−5 dB','Activo']
};
function currentMode(){return document.querySelector('input[name=mode]:checked').value;}
function updateMode(){
 const m=modes[currentMode()];
 $('custom').hidden=currentMode()!=='custom';
 document.querySelector('.settings').hidden=!$('custom').hidden;
 if(!$('custom').hidden){$('modeHint').textContent=m[1];return;}
 $('modeHint').textContent=m[1];
 document.querySelectorAll('.settings strong').forEach((n,i)=>{
   n.textContent=m[i+2];n.classList.toggle('active',i===3&&currentMode()==='fast');
 });
}
document.querySelectorAll('input[name=mode]').forEach(n=>n.onchange=updateMode);
updateMode();

let lastFile=null;
const specs=[
 ['speed','Velocidad',.4,3,.0001,1,'×'],
 ['pitch','Tono',-24,24,.01,0,'st'],
 ['gain','Volumen',-30,12,.1,0,'dB'],
 ['ceiling','Techo del limitador',-12,0,.1,-1,'dB'],
 ['bass','Bajos · 90 Hz',-12,12,.5,0,'dB'],
 ['mid','Medios · 1 kHz',-12,12,.5,0,'dB'],
 ['treble','Agudos · 8.5 kHz',-12,12,.5,0,'dB']
];
for(const [key,title,min,max,step,value,unit] of specs){
 const wrap=document.createElement('div');
 wrap.innerHTML='<label for="'+key+'">'+title+'</label><input type="number" aria-label="'+title+'"><small>'+unit+'</small><input type="range">';
 const [box,rail]=wrap.querySelectorAll('input');
 for(const field of [box,rail])Object.assign(field,{min,max,step,value});
 rail.id=key;box.id=key+'Box';
 rail.oninput=()=>{box.value=rail.value;syncMix()};
 box.oninput=()=>{if(box.value!==''&&box.validity.valid){rail.value=box.value;syncMix()}};
 box.onchange=()=>{rail.value=box.value===''?rail.value:box.value;box.value=rail.value;syncMix()};
 $('sliders').append(wrap);
}
function setMix(key,v){$(key).value=v;$(key+'Box').value=$(key).value}
function syncMix(){
 for(const key of ['pitch','ceiling']){
   const off=key==='pitch'?$('link').checked:!$('limit').checked;
   $(key).disabled=$(key+'Box').disabled=off;
 }
 if($('link').checked)setMix('pitch',(12*Math.log2(+$('speed').value)).toFixed(2));
}
function settings(){
 const q={link:+$('link').checked,limit:+$('limit').checked,quality:+$('quality').value};
 for(const [k] of specs)q[k]=+$(k).value;
 if(q.link&&q.speed===.4348)q.speed=1/2.3;
 return q;
}
$('link').onchange=$('limit').onchange=syncMix;
$('resetMix').onclick=()=>{
 $('link').checked=false;$('limit').checked=true;$('quality').value=256;
 for(const [key,,,,,v] of specs)setMix(key,v);
 syncMix();
};
$('undoSpeed').onclick=()=>{$('resetMix').click();$('link').checked=true;$('limit').checked=false;setMix('speed',.4348);syncMix()};
$('again').onclick=()=>{if(lastFile)enqueue([lastFile])};
syncMix();
