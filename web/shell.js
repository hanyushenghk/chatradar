import { snapshot, session, openTasks, personal, modern, browserMode } from './state.js';
import { icon } from './icons.js';
import { $, root, modal, act, avatar, btn, ib } from './components.js';
import { esc, fmt, weekday } from './format.js';
import { dashboard } from './dashboard.js';
import { followPage, tasksPage } from './topics.js';
import { searchPage } from './messages.js';
import { reportsPage } from './reports.js';
import { settingsPage } from './settings.js';

const pages={brief:['brief','每日简报'],follow:['star','关注议题'],tasks:['task','待办清单'],search:['search','消息检索'],reports:['archive','日报记录'],settings:['settings','偏好设置']};

function navItem(key,extra=''){
  const [ic,label]=pages[key];
  return `<button ${act('nav',key)} class="navitem ${session.page===key&&!session.viewGroup?'selected':''}" ${session.page===key&&!session.viewGroup?'aria-current="page"':''}>${icon(ic,19)}<span>${label}</span>${extra}</button>`;
}

function sidebar(){
  let n=openTasks().length;
  return `<aside class="side" aria-label="主导航">
  <button class="wordmark" ${act('nav','brief')}><img src="/favicon.svg" alt="">ChatRadar</button>
  <nav>${navItem('brief')}${navItem('follow')}${navItem('tasks',n?' <b class="pill">'+n+'</b>':'')}${navItem('search')}${navItem('reports')}
  ${modern()&&!browserMode?`<a class="navitem devlink" href="/progress.html">${icon('trend',19)}<span>开发进度</span><small>V0.4</small></a>`:''}</nav>
  <div class="sidegroups"><div class="sideheading">群聊<span>${snapshot.brief.groups.length}</span></div>
  ${snapshot.brief.groups.map(g=>`<button class="navitem groupnav ${session.viewGroup===g.name?'selected':''}" ${act('group',g.name)}>${avatar(g.name)}<span title="${esc(g.name)}">${esc(g.name)}</span><small>${g.count}</small></button>`).join('')||btn('import','导入群聊','plus','','link')}
  </div><div class="asidefoot">${navItem('settings')}
  <button class="workspace" ${act('space')} aria-label="切换空间"><span class="spaceicon">${icon(personal()?'shield':'layers',18)}</span>
  <span>${personal()?'我的空间':'演示空间'}<small>${personal()?(browserMode?'仅存于此浏览器':'仅保存在本机'):'使用虚构数据'}</small></span>${icon('swap',16)}</button>
  </div></aside>`;
}

function calendar(){
  const prev=snapshot.dates.find(d=>d<snapshot.date),next=[...snapshot.dates].reverse().find(d=>d>snapshot.date);
  return `<div class="datebox">
  <button ${act('day',prev)} aria-label="上一期" ${prev?'':'disabled'}>${icon('back',15)}</button>
  <button ${act('calendar')} class="date">${icon('calendar',15)}${fmt(snapshot.date,snapshot.date.slice(0,4)!==snapshot.today.slice(0,4))} ${weekday(snapshot.date)}${icon('down',13)}</button>
  <button ${act('day',next)} aria-label="下一期" ${next?'':'disabled'}>${icon('chev',15)}</button></div>`;
}

function header(){
  return `<header class="top">
  ${ib('menu','展开导航','menu','','mob')}<h1>${esc(session.viewGroup||pages[session.page][1])}</h1>
  ${['settings','reports'].includes(session.page)?'':calendar()}
  <div class="actions">
  ${session.page==='brief'&&snapshot.brief.count&&!session.viewGroup?`<button class="secondary export" ${act('export')} title="导出简报" aria-label="导出简报">${icon('download',16)}<span>导出简报</span></button>`:''}
  <button class="primary" ${act('import')}>${icon('upload',16)}<span>导入聊天</span></button></div>
  </header>`;
}

export function render(){
  const saved=document.activeElement?.closest?.('[data-act]');
  const pos=$('.side')?.scrollTop||0;
  const view={brief:dashboard,follow:followPage,tasks:tasksPage,search:searchPage,reports:reportsPage,settings:settingsPage}[session.page];
  document.title=(session.viewGroup||pages[session.page][1])+' · ChatRadar';
  root.innerHTML=`${sidebar()}<button class="scrim" aria-label="收起导航" ${act('menu')}></button><main id="main" tabindex="-1">${header()}<div class="wrap">${view()}</div></main>`;
  $('.side').scrollTop=pos;root.classList.remove('expanded');
  if(saved instanceof HTMLElement&&!modal.open)Array.from(root.querySelectorAll('[data-act]')).find(x=>x.dataset.act===saved.dataset.act&&x.dataset.id===saved.dataset.id)?.focus({preventScroll:true});
}
