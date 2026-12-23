import { session, snapshot, messageById, groupMessages } from './state.js';
import { icon } from './icons.js';
import { $, act, avatar, btn, empty, more } from './components.js';
import { esc, num, stamp } from './format.js';
import { show } from './dialog.js';
import { searchMessages, reportContext, mediaSummary, messageOrigin } from './messages-model.js';
import { staleSources } from './reports-model.js';

export function mediaNote(ids){
  const label=mediaSummary(ids,messageById);
  return label?`<small class="media-note">含${label}</small>`:'';
}

export function msgRow(m,sourceNumber){
  const mark=sourceNumber?`<span class="source-number">${sourceNumber}</span>`:avatar(m.group);
  return `<button class="result" ${act('context',m.id)}>${mark}<div><div class="line"><b>${esc(m.sender)}</b><span>${esc(m.group)}${messageOrigin(m)}</span><time>${stamp(m.at)}</time></div><p>${esc(m.text)}</p></div>${icon('chev',16)}</button>`;
}

export function matches(){
  const list=session.viewGroup?(groupMessages.get(session.viewGroup)||[]):snapshot.messages;
  const found=searchMessages(list,session.query,session.viewGroup?snapshot.date:'');
  return `<p class="quiet">${session.viewGroup?'当日群消息':'截至 '+snapshot.date+' 的全部已导入原文，包含已过滤的消息'} · 共 ${num(found.length)} 条</p>${found.length?`<div class="panel">${found.slice(-session.cap).reverse().map(m=>msgRow(m)).join('')}</div>${more(found.length)}`:empty('找不到匹配消息','换一个关键词或选择其他日期试试。')}`;
}

export function searchPage(){
  const group=snapshot.brief.groups.find(g=>g.name===session.viewGroup);
  return `<div class="narrow">${group?`<div class="panel block"><div class="widgettitle">${avatar(group.name)}<h3>群聊概览</h3></div><p>${esc(group.summary)}</p></div>`:''}
  <label class="searchbox">${icon('search',21)}<input id="q" type="search" placeholder="搜索原文、发言人或群名" value="${esc(session.query)}" aria-label="搜索原文、发言人或群名"></label>
  <div id="matches">${matches()}</div></div>`;
}

export function context(id) {
  const m=messageById.get(id);
  if(!m)return;
  const reportDay=session.dialogData?.reportDate;
  const report=reportDay&&snapshot.reports.find(r=>r.date===reportDay);
  const stale=staleSources(report);
  const messages=groupMessages.get(m.group);
  const list=reportDay?reportContext(messages,reportDay,stale):messages;
  const i=list.findIndex(x=>x.id===id);
  if(i<0||(reportDay&&!report))return;
  const nav=session.dialogData?.digest?btn('digest-source','返回来源','back',reportDay||'','link'):session.dialogData?.section?btn('return-topic','返回议题','back','','link'):'';
  show('消息上下文',`<div class="widgettitle">${avatar(m.group)}<h3>${esc(m.group)}</h3></div><small>同群相邻消息，包含按偏好过滤的原文</small>
  <div class="context">${list.slice(Math.max(0,i-2),i+3).map(x=>`<article class="${x===m?'focused':''}"><b>${esc(x.sender)}</b><time>${stamp(x.at)}${messageOrigin(x)}</time><p>${esc(x.text)}</p>${x===m?btn('copy','复制原文','copy',id,'link'):''}</article>`).join('')}</div>`,true,nav+`<span class="end"></span>${i>0?btn('context','上一条','back',list[i-1].id):''}${i<list.length-1?btn('context','下一条','chev',list[i+1].id):''}`);
  $('.focused')?.scrollIntoView({block:'nearest'});
}
