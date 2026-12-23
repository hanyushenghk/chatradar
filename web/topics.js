import { api } from './api.js';
import { snapshot, session, messageById, topicById, relevant, followed, openTasks } from './state.js';
import { icon } from './icons.js';
import { $, act, avatar, btn, empty, ib, more, tabs } from './components.js';
import { esc, fmt } from './format.js';
import { show, close } from './dialog.js';
import { mediaNote, msgRow } from './messages.js';
import { messageOrigin } from './messages-model.js';

const kinds={opportunity:['bolt','商机线索'],action:['task','待办提醒'],news:['msg','群聊动态'],update:['trend','新进展']};

function star(t) {
  const on=followed(t);
  return `<button ${act('follow',t.id)} class="iconbtn star ${on?'on':''}" aria-label="${on?'取消关注':'关注议题'}" title="${on?'取消关注':'持续关注此议题'}" aria-pressed="${on}">${icon('star',19,on)}</button>`;
}

function category(t){
  let [ic,s]=kinds[t.kind]||kinds.news;
  return `<span class="badge ${esc(t.kind)}">${icon(ic,13)}${s}</span>`;
}

function card(t){
  const history=t.history.length>1, last=messageById.get(t.ids[t.ids.length-1]), duplicate=t.ids.length-t.unique;
  return `<article class="topic panel">
  <div class="meta">${category(t)}
  ${t.hits.length?`<span class="hit" title="此议题在所选日或此前曾命中关注词"># ${esc(t.hits.join(' · '))}</span>`:''}
  <time>${last?.at.startsWith(snapshot.date)?last.at.slice(11,16):fmt(last.at.slice(0,10))}</time>${star(t)}</div>
  <h3><button ${act('topic',t.id)}>${esc(t.title)}</button></h3>
  <p class="abstract">${esc(t.summary)}</p>
  ${mediaNote(t.ids)}
  <footer><button class="source" ${act('topic',t.id)} title="${esc(t.groups.join('、'))}"><span class="stack">${t.groups.slice(0,4).map(s=>avatar(s,true)).join('')}</span>
  ${t.groups.length===1?esc(t.groups[0]):t.groups.length+' 个群聊'} · ${t.ids.length} 条消息</button>
  ${duplicate?`<small class="dupes">含 ${duplicate} 条重复</small>`:''}
  <div class="footact">${history?btn('history','时间线','clock',t.id,'link subtle timeline-btn'):''}
  <button class="link" ${act('topic',t.id)}>查看原文${icon('arrow',15)}</button></div></footer></article>`;
}

export function feed(){
  const a=snapshot.brief.topics,r=a.filter(relevant),opp=a.filter(t=>t.kind==='opportunity'),show=session.filter==='all'?a:session.filter==='mine'?r:opp;
  return `<section class="stream"><div class="sectionhead">${tabs([['all','全部议题',a.length],['mine','与我相关',r.length],['opp','商机',opp.length]])}${ib('keywords','调整关注与排除词','filter')}</div>
  ${show.slice(0,session.cap).map(card).join('')||empty('暂时没有匹配的议题','可以换个筛选条件，或调整关注词和排除词。',btn('keywords','调整关注词','filter'))}${more(show.length)}</section>`;
}

export function taskRow(t,full=false) {
  const done=snapshot.prefs.done.includes(t.id);
  return `<div class="taskrow ${done?'completed':''}">
  <button class="tick" role="checkbox" aria-checked="${done}" aria-label="${done?'恢复待办':'完成待办'} ${esc(t.text)}" ${act('done',t.id)}><span>${done?icon('check',14):''}</span></button>
  <button class="tasktext" ${act('context',t.id)}><span>${esc(t.text)}</span><small>${esc(t.group)} · ${t.at.slice(11,16)}${messageOrigin(messageById.get(t.id))}</small></button>${full?btn('context','查看原文','',t.id,'link'):''}</div>`;
}

export function followPage(){
  const related=snapshot.brief.topics.filter(relevant),dormant=snapshot.brief.dormant||[];
  const active=session.filter==='star'?related.filter(followed):related, old=session.filter==='star'?dormant.filter(followed):dormant;
  return `<div class="narrow"><div class="panel block"><div class="widgettitle">${icon('target')}<h3>按兴趣追踪</h3>${btn('keywords','管理关注词','pencil','','link end')}</div>
  <div class="chips">${snapshot.prefs.keywords.map(k=>`<span>${esc(k)}</span>`).join('')||'<small>尚未添加关注词</small>'}</div><p class="quiet">点星标持续关注议题。关注词也会匹配此前的讨论，打开时间线可核对每天的新进展。</p></div>
  ${tabs([['all','全部相关',related.length+dormant.length],['star','星标关注',[...related,...dormant].filter(followed).length]])}
  ${active.slice(0,session.cap).map(card).join('')||empty('所选日期没有匹配的新进展','关注新议题后，会在这里展示相关消息。',btn('nav','去看简报','arrow','brief','link'))}
  ${old.length?`<h3 class="splitlabel">此前的讨论 · 当天未更新</h3>${old.slice(0,session.cap).map(card).join('')}`:''}
  ${more(Math.max(active.length,old.length))}</div>`;
}

export function tasksPage(){
  const all=snapshot.brief.tasks,n=openTasks().length,shown=all.filter(t=>session.filter==='all'||snapshot.prefs.done.includes(t.id)===(session.filter==='done'));
  return `<div class="narrow">${tabs([['all','全部',all.length],['open','待完成',n],['done','已完成',all.length-n]])}
  ${shown.length?`<div class="panel block tasks">${shown.slice(0,session.cap).map(t=>taskRow(t,true)).join('')}</div>${more(shown.length)}`:empty('没有符合条件的待办','当日导入的明确请求、提醒和截止日期会出现在这里。')}
  <p class="quiet">根据群内措辞自动提取，可能与他人有关。请查看原文确认责任人。</p></div>`;
}

export function showTopic(id,section='topic',day='',limit=40){
  const t=topicById.get(id);if(!t)return;
  const row=t.history.find(h=>h.date===day)||t.history[t.history.length-1];
  session.dialogData={id,section,day:row.date,limit};
  const ids=row.ids;
  const footer=`<div class="widgettitle">${category(t)}<span class="hit">${esc(t.hits.map(k=>'# '+k).join(' · '))}</span>${star(t)}</div>
  <h2 class="detailtitle">${esc(t.title)}</h2><p>${esc(row.summary)}</p>${mediaNote(ids)}
  <span class="quiet">本地规则摘录 · ${fmt(row.date,true)} · ${ids.length} 条消息</span>
  ${snapshot.aiEnabled?`<div id="aibox">${btn('ai','用本机 AI 总结'+(ids.length>30?'最近 30 条':''),'spark')}</div>`:''}
  <div class="tabs detailtabs">${[['topic','消息原文'],['history','议题时间线 · '+t.history.length+' 天']].map(([k,s])=>`<button class="${section===k?'active':''}" ${act(k,id)}>${s}</button>`).join('')}</div>`;
  const body=section==='history'?`<div class="timeline">${t.history.slice().reverse().map(h=>`<div><strong>${fmt(h.date,true)}</strong> <small>${h.ids.length} 条消息</small><p>${esc(h.summary)}</p>${btn('evidence','查看当天原文','arrow',h.date,'link')}</div>`).join('')}</div>`:
    `<div class="evidence">${ids.slice(0,limit).map(i=>msgRow(messageById.get(i))).join('')}${limit<ids.length?btn('evidence-more','加载更多原文','down','','link'):''}</div>`;
  show('议题详情',footer+body,true);
}

export function rerenderDialog(){
  if(session.dialogData){
    const {id,section,day,limit}=session.dialogData;
    if(topicById.has(id))showTopic(id,section,day,limit);else close();
  }
}

export async function summarizeTopic(el){
  const row=topicById.get(session.dialogData.id).history.find(h=>h.date===session.dialogData.day),box=$('#aibox');
  el.disabled=true;el.textContent='正在本机生成…';
  try{
    const r=await api('/api/ai',{space:session.space,ids:row.ids.slice(-30)});
    box.innerHTML='<h4>本机 AI 摘要 · 请核对原文</h4><p>'+esc(r.summary)+'</p>';
  }catch(e){el.disabled=false;el.textContent='重新生成';if(box.isConnected)throw e;}
}
