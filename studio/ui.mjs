import {AnimationMixer,LoopOnce,Box3} from 'three';
import {inspectGLB,byteLimit} from '../src/glb.mjs';
import {makeExample} from '../examples/sample-glb.mjs';
const $=id=>document.getElementById(id);
let model, data, report, mixer, action, job, revision=0, ranges=[];
const url=URL.createObjectURL(new Blob([WORKER_SOURCE],{type:'text/javascript'}));
const canvas=$('view'), pen=canvas.getContext('2d');
const controls=['a','b','clip','fps','sub'];
function clear(){
  job?.terminate();
  action?.stop();
  report=null;
  $('go').disabled=!model;
  $('go').textContent='Проверить';
  $('save').disabled=$('next').disabled=$('pos').disabled=true;
  $('result').textContent='Выберите параметры';
  for(const id of ['msg','clock','keys','bar']) $(id).replaceChildren();
  pen.clearRect(0,0,canvas.width,canvas.height);
}
function fail(error){
  clear();
  $('result').textContent='Проверка не выполнена';
  $('msg').style.color='#ff997d';
  $('msg').textContent=error.message;
}
function draw(){
  if(!report)return;
  const i=+$('pos').value, r=report;
  const t=Math.min(r.clip.seconds,i/(r.fps*r.substeps));
  action.paused=false;
  mixer.setTime(t);
  model.scene.updateMatrixWorld(true);
  model.scene.traverse(o=>o.skeleton?.update());
  const boxes=r.objects.map(o=>new Box3().setFromObject(model.objects[o.id],true));
  const axis=$('axis').value, x=axis==='side'?'z':'x', y=axis==='z'?'z':'y';
  const bounds=boxes[0].clone().union(boxes[1]);
  const w=bounds.max[x]-bounds.min[x], h=bounds.max[y]-bounds.min[y];
  const scale=Math.min(900/Math.max(.001,w),310/Math.max(.001,h));
  pen.clearRect(0,0,1060,420);
  pen.fillStyle='#384552';
  for(let px=10;px<1060;px+=30)for(let py=10;py<420;py+=30)pen.fillRect(px,py,2,2);
  boxes.forEach((box,k)=>{
    const l=530+(box.min[x]-bounds.min[x]-w/2)*scale;
    const top=210-(box.max[y]-bounds.min[y]-h/2)*scale;
    const width=Math.max(2,(box.max[x]-box.min[x])*scale),height=Math.max(2,(box.max[y]-box.min[y])*scale);
    pen.strokeStyle=k?'#ffd191':'#8acbfd';pen.lineWidth=4;
    pen.fillStyle=pen.strokeStyle+'33';pen.fillRect(l,top,width,height);pen.strokeRect(l,top,width,height);
    pen.fillStyle=pen.strokeStyle;pen.font='bold 25px system-ui';pen.fillText(k?'B':'A',l+width/2-9,k?top+height+32:top-12);
  });
  const hit=ranges.some(([a,b])=>i>=a&&i<=b);
  $('clock').style.color=hit?'#ff997d':'#b0ec87';
  $('clock').textContent='Кадр '+i/r.substeps+'  /  '+t.toFixed(3)+' с'+(hit?'  ·  Контакт габаритов':'');
}
function done(r){
  job.terminate();
  report=r;
  $('go').disabled=false;
  $('go').textContent='Проверить снова';
  $('result').textContent=r.ok?'Пересечений не найдено':'Есть возможное пересечение';
  $('msg').style.color=r.ok?'#b0ec87':'#ff997d';
  $('msg').textContent=(r.ok?'':'Первый кадр '+r.hits[0].frame+' · '+r.hits[0].time.toFixed(3)+' с · ')+r.hits.length+' из '+r.framesChecked+' проб с пересечением';
  $('save').disabled=$('pos').disabled=false;
  $('next').disabled=r.ok;
  $('pos').max=r.framesChecked-1;
  ranges=[];
  for(const hit of r.hits){
    const i=hit.frame*r.substeps, last=ranges.at(-1);
    if(last && i===last[1]+1) last[1]=i;
    else ranges.push([i,i]);
  }
  for(const [a,b] of ranges){
    const s=document.createElement('i');
    s.style.left=100*a/r.framesChecked+'%';
    s.style.width='max(2px,'+(100*(b-a+1)/r.framesChecked)+'%)';
    $('bar').append(s);
  }
  r.objects.forEach((o,i)=>{
    const label=document.createElement('span');
    label.textContent=(i?'B   ':'A   ')+o.name;
    $('keys').append(label);
  });
  mixer=new AnimationMixer(model.scene);
  action=mixer.clipAction(model.animations[r.clip.id]).setLoop(LoopOnce,1);
  action.clampWhenFinished=true;action.play();
  $('pos').value=ranges[0]?.[0]??0;
  draw();
}
function run(){
  clear();
  if(!model)return;
  if($('a').value===$('b').value)return fail(new Error('Выберите два разных объекта.'));
  if(!$('fps').value || !$('fps').checkValidity())return fail(new Error('Укажите от 1 до 240 кадров в секунду.'));
  $('go').disabled=true;
  $('result').textContent='Проверяем анимацию…';
  $('go').textContent='Идёт проверка…';
  const current=job=new Worker(url);
  current.onmessage=({data})=>{
    if(current!==job)return;
    if(data.error)fail(new Error(data.error));else done(data.report);
  };
  current.onerror=e=>{if(current===job)fail(e);};
  current.postMessage({data,options:{a:+$('a').value,b:+$('b').value,clip:+$('clip').value,fps:+$('fps').value,substeps:+$('sub').value}});
}
async function load(file){
  const turn=++revision;
  model=null;clear();
  for(const id of ['a','b','clip']) $(id).replaceChildren();
  $('name').textContent=file?.name??'Пример · Ящик и стойка';
  try {
    if(file?.size>byteLimit) throw new Error('Файл больше 64 МБ.');
    const bytes=file?await file.arrayBuffer():makeExample();
    const m=await inspectGLB(bytes);
    if(turn!==revision)return;
    if(!m.clips.length||m.nodes.length<2)throw new Error('Нужны анимация и два объекта с сетками.');
    model=m;data=bytes;
    for(const id of ['a','b','clip']){
      const options=id==='clip'?m.clips:m.nodes;
      for(const row of options) $(id).add(new Option(row.name+' ['+row.id+']',row.id));
    }
    const leaves=m.nodes.filter(n=>m.objects[n.id].isMesh);
    $('a').value=leaves[0]?.id??0;
    $('b').value=leaves[1]?.id??1;
    clear();
    if(!file)run();
  } catch(e){if(turn===revision)fail(e);}
}
for(const id of controls) $(id).oninput=clear;
$('go').onclick=run;
$('demo').onclick=()=>load();
$('pick').onclick=()=>$('file').click();
$('file').onchange=e=>{const f=e.target.files[0];if(f)load(f);e.target.value='';};
$('pos').oninput=$('axis').onchange=draw;
$('next').onclick=()=>{$('pos').value=(ranges.find(r=>r[0]>+$('pos').value)??ranges[0])[0];draw();};
$('save').onclick=()=>{
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:'application/json'}));
  link.download='preflight.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
load();
