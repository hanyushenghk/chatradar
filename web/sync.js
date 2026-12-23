import { session, snapshot, setState, selectPage, browserMode } from './state.js';
import { api, fetchState } from './api.js';
import { root, modal, btn, empty, toast } from './components.js';
import { esc } from './format.js';
import { render } from './shell.js';
import { digestChanged } from './reports-model.js';

export async function load(day,sp=session.space,reset=false){
  let request=++session.version;
  const data=await fetchState(sp,day);
  if(request!==session.version)return;
  setState(data);
  if(reset)selectPage('brief');
  render(); if(reset) window.scrollTo(0,0);
}

export async function mutate(patch,cb) {
  if(session.busy)return;
  session.busy=true;session.version++;
  try{
    await api('/api/prefs',{space:session.space,patch});
    const data=await fetchState(session.space,snapshot.date);
    setState(data);render();if(cb)cb();
  } finally {session.busy=false;}
}

export async function boot(){
  const retry=root.querySelector('[data-act="retry"]');
  if(retry instanceof HTMLButtonElement){
    if(retry.disabled)return;
    retry.disabled=true;
    retry.textContent='正在重试…';
  }
  try{await load('');}catch(e){root.innerHTML=empty(browserMode?'无法打开浏览器简报':'无法打开本机简报',esc(e.message),btn('retry','重试','refresh'));}
}

let polling=false;

async function poll(){
  if(!snapshot||polling||session.busy||(!snapshot.prefs.schedule&&!snapshot.prefs.watch&&!snapshot.intake?.enabled&&!snapshot.reports.some(r=>r.digestPending))||modal.open||(document.hidden&&!session.allowNotify))return;
  const request=session.version;
  polling=true;
  try{
    const data=await fetchState(session.space,snapshot.date);
    if(request!==session.version||session.busy||modal.open)return;
    const report=data.reportDates?.[0];
    if(report&&report!==snapshot.reportDates?.[0]){
      if(session.allowNotify&&Notification.permission==='granted'){
        try{new Notification('ChatRadar · 日报已就绪',{body:'在日报记录中查看最新一期。'});}catch{}
      }
      toast('新一期简报已送达日报记录');
    }
    const changed=data.lastImport!==snapshot.lastImport||data.inbox[0]?.at!==snapshot.inbox[0]?.at||report!==snapshot.reportDates?.[0]||data.today!==snapshot.today||
      data.brief.count!==snapshot.brief.count||data.demoActive!==snapshot.demoActive||data.intake?.enabled!==snapshot.intake?.enabled||digestChanged(data,snapshot);
    if(changed){
      if(session.page==='settings'&&session.editing)return;
      if((snapshot.date===snapshot.today&&data.today!==snapshot.today)||(data.lastImport!==snapshot.lastImport&&data.dates[0]&&(!snapshot.dates.length||snapshot.date===snapshot.dates[0]))){
        await load(data.today!==snapshot.today?data.today:data.dates[0]);return;
      }
      setState(data);render();
    }
  }catch{toast(browserMode?'暂时无法更新浏览器简报，稍后会自动重试。':'本机服务暂时无法连接，稍后会自动重试');}finally{polling=false;}
}

export function startPolling(){
  setInterval(poll,22000);
  setInterval(()=>{if(session.page==='reports'&&snapshot?.reports.some(r=>r.digestPending))poll();},5000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll();});
}
