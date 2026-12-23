import { esc, stamp } from './format.js';
import { icon } from './icons.js';
import { session } from './state.js';

export const $=q=>document.querySelector(q), root=$('#app'), modal=$('#modal');

const groupIds=new Map(['AI 出海研究社','独立开发者茶馆','SEO 增长实验室','跨境电商圈','产品设计交流','周末徒步小队'].map((s,i)=>[s,i]));

export const act=(a,id='')=>`data-act="${a}" data-id="${esc(id)}"`;
export const btn=(a,label,ic,id='',cls='secondary')=>`<button type="button" ${act(a,id)} class="${cls}">${ic?icon(ic,16):''}${esc(label)}</button>`;
export const ib=(a,title,ic,id='',cls='')=>`<button type="button" ${act(a,id)} class="iconbtn ${cls}" title="${esc(title)}" aria-label="${esc(title)}">${icon(ic)}</button>`;

let timer;

export function toast(s) {
  clearTimeout(timer);
  const el=$('#toast'); el.textContent=s; el.classList.add('show');
  timer=setTimeout(()=>el.classList.remove('show'),3300);
}

export function error(e){
  const s=e.message||'操作失败，请重试';
  if(modal.open){const box=$('#modal-error'); if(box){box.textContent=s;box.hidden=false;box.scrollIntoView({block:'nearest'});return;}}
  toast(s);
}

export function avatar(name,mini=false){
  let key=groupIds.get(name)??Array.from(name).reduce((h,c)=>(h*7+c.codePointAt(0))%6,0);
  return `<span class="avatar a${key} ${mini?'mini':''}" title="${esc(name)}">${icon(['spark','code','trend','bag','layers','hills'][key],mini?13:16)}</span>`;
}

export function empty(head,desc,action=''){
  return `<div class="panel empty"><div class="emptyicon">${icon('msg',26)}</div><h3>${head}</h3><p>${desc}</p>${action}</div>`;
}

export function tabs(options){
  return `<div class="tabs">${options.map(([k,s,n])=>`<button ${act('tab',k)} class="${session.filter===k?'active':''}" aria-pressed="${session.filter===k}">${s} <span>${n}</span></button>`).join('')}</div>`;
}

export function more(n){return n>session.cap?btn('more','继续加载 · 剩余 '+(n-session.cap)+' 项','down','','secondary more'):'';}

export function resultLine(r){
  const media=r.media;
  const counts=media?[[media.audio,'语音转写'],[media.image,'图片识别'],[media.reused,'已复用'],[media.skipped,'跳过附件'],[media.failed,'识别失败']]
    .filter(([n])=>n>0).map(([n,label])=>label+' '+esc(n)+' 个').join(' · '):'';
  return `<div class="importline"><b>${esc(r.name)}</b><small>${r.at?stamp(r.at):''}</small>
  ${r.error?`<p class="bad">${esc(r.error)}</p>`:`<p>新增 ${esc(r.added)} 条 · 重复 ${esc(r.duplicates)} 条 · 跳过 ${esc(r.skipped)} 条${r.updated?' · 更新 '+esc(r.updated)+' 条':''}</p>`}
  ${counts?`<p class="media-note">${counts}</p>`:''}
  ${(r.warnings||[]).filter(w=>!r.error?.includes(w)).map(w=>`<small>${esc(w)}</small>`).join('')}</div>`;
}
