import { snapshot, messageById, personal, priorityViews } from './state.js';
import { icon } from './icons.js';
import { act, btn } from './components.js';
import { esc, num } from './format.js';
import { messageOrigin } from './messages-model.js';
import { importance, supplementedHint, importantItems } from './reports-model.js';

function importantRow({id,kinds,msg,stale}){
  const labels=kinds.map(k=>`<span class="important-tag tag-${importance.indexOf(k)}">${k}</span>`).join('');
  if(!msg)return `<div class="important-row unavailable">${labels}<span>${stale?supplementedHint:'原文不可用'+(personal()?'':'，演示数据会按日期更新')}</span></div>`;
  return `<button class="important-row" ${act('important-context',id)}>
    <span class="important-meta">${labels}<small class="${msg.media||msg.mediaKinds?.length?'with-media':''}">${esc(msg.group)} · ${esc(msg.sender)}${messageOrigin(msg)}</small><time>${esc(msg.at.slice(11,16))}</time></span>
    <span class="important-quote">${esc(msg.text)}</span>${icon('chev',16)}</button>`;
}

export function importantPanel(report){
  const day=report?.date||snapshot.date, key=report?day:'current';
  const items=importantItems(report||snapshot.brief,day,messageById);
  if(!items.length){
    const note=report&&!Array.isArray(report.important)?'此期日报没有保存重要消息列表。':'未识别到重要消息，可查看完整议题。';
    return `<div class="important-none${report?'':' panel'}">${icon('bell',16)}${note}</div>`;
  }
  const {kind='全部',limit=2,open=!report}=priorityViews.get(key)||{};
  const shown=kind==='全部'?items:items.filter(item=>item.kinds.includes(kind));
  const filters=['全部',...importance].map(k=>{
    const n=k==='全部'?items.length:items.filter(item=>item.kinds.includes(k)).length;
    return `<button ${act('important-filter',k)} aria-pressed="${kind===k}" ${n?'':'disabled'}>${k}<span>${num(n)}</span></button>`;
  }).join('');
  return `<details class="important${report?' report-important':' panel'}" data-key="${key}" ${open?'open':''}>
    <summary>${icon('bell',17)}重要消息 <span class="pill">${num(items.length)}</span><small>按原话标记，请核对状态</small>${icon('down',17)}</summary>
    <div class="important-filters" role="group" aria-label="筛选重要消息">${filters}</div>
    <div class="important-list">${shown.slice(0,limit).map(importantRow).join('')}</div>
    <div class="important-foot"><small role="status">${kind} · 已显示 ${num(Math.min(limit,shown.length))} / ${num(shown.length)} 条</small>
    ${shown.length>limit?btn('important-more',limit===2?'查看全部':'继续加载','down',key,'link'):''}
    ${limit>2?btn('important-less','仅看前两条','',key,'link'):''}</div></details>`;
}

export function updateImportant(a,id,el){
  const block=el.closest('.important'),key=block.dataset.key;
  const {kind='全部',limit=2}=priorityViews.get(key)||{};
  priorityViews.set(key,{open:true,kind:a==='important-filter'?id:kind,
    limit:a==='important-more'?(limit===2?30:limit+30):2});
  const parent=block.parentElement;
  block.outerHTML=importantPanel(key==='current'?null:snapshot.reports.find(r=>r.date===key));
  const fresh=parent.querySelector('.important');
  const target=a==='important-more'?fresh.querySelectorAll('button.important-row')[limit]:
    a==='important-less'?fresh.querySelector('summary'):fresh.querySelector('[aria-pressed=true]');
  (target||fresh.querySelector('summary')).focus();
}

export function rememberImportant(event){
  if(event.target.matches('details.important')){
    const {key}=event.target.dataset;
    priorityViews.set(key,{...priorityViews.get(key),open:event.target.open});
  }
}
