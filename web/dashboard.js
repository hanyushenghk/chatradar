import { snapshot, session, personal, relevant, openTasks, modern, browserMode } from './state.js';
import { icon } from './icons.js';
import { landscape } from './art.js';
import { act, avatar, btn, empty, ib } from './components.js';
import { esc, fmt, num, stamp } from './format.js';
import { importantPanel } from './important.js';
import { feed, taskRow } from './topics.js';
import { mediaNote } from './messages.js';

function hero(){
  let b=snapshot.brief,n=b.topics.filter(relevant).length,from=snapshot.date===snapshot.today?'今日':'当日';
  let line=n?`${from}有 <em>${n}</em> 个议题值得关注`:b.topics.length?`${from}共整理了 <em>${b.topics.length}</em> 个议题`:'已按偏好过滤全部议题';
  return `<section class="hero">${landscape}
  <div class="herotext"><div class="eyebrow">${icon('spark',17)}${from}概览${personal()?'':'<small class="sample">演示数据</small>'}</div>
  <h2>${line}</h2>
  <div class="stats">${[['group',b.groups.length,'个群聊'],['msg',num(b.count),'条消息'],['task',openTasks().length,'项待办']].map(([ic,n,s])=>`<span>${icon(ic,17)}<b>${n}</b>${s}</span>`).join('')}</div>${modern()?briefTools():''}</div></section>`;
}

function progressLink(){
  if(browserMode)return '';
  return `<a class="progresslink" href="/progress.html">V0.4 开发进度${icon('chev',13)}</a>`;
}

function briefTools(){
  const sim=snapshot.date===snapshot.today?btn('demo-event',snapshot.demoActive?'重放验证':'模拟收件',snapshot.demoActive?'refresh':'msg','receive'):
    btn('day','回到今日演示','calendar',snapshot.today);
  const loading=session.digestRun?.loading;
  return `<div class="brief-tools">
    <button ${act('digest')} class="primary" ${loading||!snapshot.brief.topics.length?'disabled':''}>${icon('spark',16)}${loading?'正在生成…':session.digestRun?'重新生成简报':'生成跨群简报'}</button>
    ${personal()?btn('nav',browserMode?'日报设置':'收件设置','settings','settings'):sim}
    ${progressLink()}</div>`;
}

function demoPanel(){
  if(personal()||snapshot.date!==snapshot.today||(!session.receipt&&!snapshot.demoActive))return '';
  if(session.receipt?.error)return `<div class="brief-notice panel" role="alert"><span>${esc(session.receipt.error)}</span>${btn('demo-event','重试','refresh',session.receipt.retry,'link')}</div>`;
  const topic=snapshot.brief.topics.find(t=>session.receipt?t.ids.some(id=>session.receipt.ids.includes(id)):t.title==='多语言商品图批量翻译需求');
  const info=session.receipt?`新增 ${session.receipt.added} 条 · 重复 ${session.receipt.duplicates} 条 · 忽略 ${session.receipt.ignored} 条`:'今日模拟消息已加入简报';
  return `<section class="brief-notice panel">
    <div role="status"><b>WhatsApp Business 模拟收件</b><small>${info} · 仅虚构数据</small></div>
    <div class="brief-status-actions">${topic?btn('topic','查看新议题','arrow',topic.id,'link'):btn('keywords','检查排除词','filter','','link')}
    ${btn('demo-event','重置演示','', 'reset','link subtle')}</div></section>`;
}

export function digestPanel(){
  const d=session.digestRun;
  if(!d)return '';
  if(d.loading)return `<div class="brief-notice panel" role="status"><b>正在本机整理 ${fmt(snapshot.date)} 的讨论…</b><span>${browserMode?'正在按议题提取原文。':'首次启动模型可能需要一两分钟，可继续浏览原文。'}</span></div>`;
  if(d.error)return `<div class="brief-notice panel" role="alert"><span>${esc(d.error)} 下方的规则摘录仍可使用。</span>${btn('digest','重试','refresh','','link')}</div>`;
  return `<section class="panel digest-result" aria-label="跨群简报">
    <div class="widgettitle">${icon('spark')}<h3>${fmt(snapshot.date)} · 跨群简报</h3>
    <span class="badge ${d.mode==='model'?'news':'update'}">${d.mode==='model'?'本机 AI · '+esc(d.provider):'本地规则摘录'}</span>${ib('dismiss-digest','收起简报','close')}</div>
    <p class="digest-content">${esc(d.summary)}</p>${mediaNote(d.ids)}
    ${d.reason?`<div class="digest-reason">${icon('info',15)}<span>${esc(d.reason)}</span></div>`:''}
    <footer><span>覆盖 ${d.groups} 个群 · 取样 ${d.ids.length} / ${d.total} 条可用消息</span>
    ${btn('digest-source','核对原文','arrow','','link')}</footer></section>`;
}

function asideCards(){
  const b=snapshot.brief,tasks=openTasks(),tags=snapshot.prefs.keywords,maximum=Math.max(...b.hourly,1);
  return `<aside class="rail">
  <section class="panel widget"><div class="widgettitle">${icon('task')}<h3>待办事项</h3><span class="pill">${tasks.length}</span>${ib('nav','查看待办清单','chev','tasks')}</div>
  ${tasks.slice(0,3).map(t=>taskRow(t)).join('')||'<p class="quiet">当前没有未完成的待办。</p>'}
  ${tasks.length>3?btn('nav','查看全部 '+tasks.length+' 项','arrow','tasks','link'):''}</section>
  <section class="panel widget"><div class="widgettitle">${icon('bars')}<h3>群聊活跃度</h3></div>
  <div class="bars" aria-label="每小时消息量">${b.hourly.map((v,i)=>`<i title="${i}:00 · ${v} 条" style="height:${Math.max(4,v/maximum*100)}%" class="${!v?'zero':v===maximum?'peak':''}"></i>`).join('')}</div>
  <div class="axis"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div>
  <div class="groupchart">${b.groups.slice(0,3).map(g=>`<button ${act('group',g.name)}>${avatar(g.name)}<span>${esc(g.name)}</span><b>${g.count} 条</b></button>`).join('')}</div></section>
  <section class="panel widget"><div class="widgettitle">${icon('target')}<h3>我的关注词</h3>${ib('keywords','管理关注词','pencil')}</div><div class="chips">${tags.map(t=>`<span>${esc(t)}</span>`).join('')||btn('keywords','添加关注词','plus','','link')}</div></section>
  <div class="notice">${icon('shield',15)}<span>${personal()?'最近导入 '+esc(stamp(snapshot.lastImport)):'演示空间 · 全部为虚构对话'}<br>本地规则摘录，点击原文核实细节</span></div>
  </aside>`;
}

export function dashboard(){
  if(!snapshot.brief.count)return empty(snapshot.dates.length?'这一天暂无已导入的消息':'导入第一份群聊记录',snapshot.dates.length?'只展示本机已有资料。请选择有记录的日期，或继续导入。':'从 WhatsApp 导出聊天记录，选择 TXT 或 ZIP。你可以一次导入多个群。',snapshot.dates.length?btn('calendar','选择日期','calendar'):btn('import','导入聊天','upload','','primary'))+(modern()?`<div class="empty-tools">${personal()?btn('nav',browserMode?'日报设置':'收件设置','settings','settings','link'):btn('day','回到今日演示','calendar',snapshot.today,'link')}${progressLink()}</div>`:'');
  return hero()+demoPanel()+importantPanel()+`<div id="digest" aria-live="polite">${digestPanel()}</div><div class="columns">${feed()}${asideCards()}</div>`;
}
