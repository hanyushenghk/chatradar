import { session, snapshot, browserMode } from './state.js';
import { icon } from './icons.js';
import { $, modal, root, act, ib } from './components.js';
import { esc, fmt, weekday } from './format.js';

let lastFocus;
let cleanup;

export function show(title,body,drawer=false,footer='',onClose){
  cleanup?.();
  cleanup=onClose;
  if(!modal.open)lastFocus=document.activeElement;
  modal.className=drawer?'drawer':'';
  modal.innerHTML=`<div class="modalhead"><h2 id="modal-heading">${esc(title)}</h2>${ib('close','关闭','close')}</div><div class="modalbody">${body}<p id="modal-error" role="alert" hidden></p></div>${footer?'<div class="modalfoot">'+footer+'</div>':''}`;
  if(!modal.open)modal.showModal();
  $('.modalbody').scrollTop=0;
  modal.querySelector('button')?.focus({preventScroll:true});
}

export function close(){
  cleanup?.();
  cleanup=undefined;
  modal.close();session.dialogData=null;
  modal.replaceChildren();
  if(lastFocus?.isConnected)lastFocus.focus({preventScroll:true});
  else if(lastFocus?.dataset?.act)Array.from(root.querySelectorAll('[data-act]')).find(b=>b.dataset.act===lastFocus.dataset.act&&b.dataset.id===lastFocus.dataset.id)?.focus({preventScroll:true});
}

export function showCalendar(){
  show('选择简报日期',`<form id="dateform"><label class="field">任意日期<input type="date" required name="date" value="${snapshot.date}"></label><button class="primary">查看</button></form>
   <h4>最近有导入记录的日期</h4>${snapshot.dates.slice(0,60).map(d=>`<button class="option" ${act('day',d)}>${fmt(d,true)} ${weekday(d)}${d===snapshot.date?icon('check'):icon('chev')}</button>`).join('')||'<p>尚未导入记录</p>'}`);
}

export function showKeywords(){
  show('管理关注词',`<form id="keywords"><p class="quiet">用逗号或换行分隔。英语不区分大小写，排除词优先。设置适用于当前空间。</p>
  <label class="field">关注词<textarea name="keywords" rows="3" placeholder="例如 SEO、Shopify、招聘">${esc(snapshot.prefs.keywords.join('，'))}</textarea></label>
  <label class="field">排除词<textarea name="exclude" rows="2" placeholder="例如 广告、抽奖">${esc(snapshot.prefs.exclude.join('，'))}</textarea></label>
  <p class="quiet">排除词会隐藏匹配的摘要、议题证据与待办，原始消息仍可检索。按词归类的议题可能随关键词更改。</p>
  <button class="primary" type="submit">保存偏好</button></form>`);
}

export function chooseSpace(){
  show('切换空间',`<p class="quiet">两个空间的消息和偏好分别保存在${browserMode?'当前浏览器，不跨设备同步':'本机'}。</p>${[['demo','演示空间','虚构的多群聊天与简报'],['personal','我的空间','我导入的聊天记录']].map(([id,s,desc])=>`<button class="option" ${act('switch',id)}><span>${s}<small>${desc}</small></span>${icon(session.space===id?'check':'chev')}</button>`).join('')}`);
}
