import { snapshot, session, messageById, setState, personal, browserMode } from './state.js';
import { api, fetchState } from './api.js';
import { $, toast, btn } from './components.js';
import { fmt } from './format.js';
import { icon } from './icons.js';
import { show } from './dialog.js';
import { digestPanel } from './dashboard.js';
import { render } from './shell.js';
import { checkDigest } from './reports-model.js';

export async function demoEvent(action,el){
  if(personal()||snapshot.date!==snapshot.today||session.busy)return;
  session.busy=true;
  const request=++session.version;
  el.disabled=true;el.textContent=action==='receive'?'收件中…':'重置中…';
  try{
    const result=await api('/api/demo-event',{space:'demo',action});
    if(!result.date||!Array.isArray(result.ids)||![result.added,result.duplicates,result.ignored].every(Number.isSafeInteger))
      throw Error('模拟收件结果不完整，请重试。');
    const fresh=await fetchState('demo',result.date);
    if(request!==session.version)return;
    setState(fresh);
    session.receipt=action==='receive'?result:null;
    session.filter='all';session.cap=30;
    toast(session.receipt?`新增 ${result.added} 条 · 重复 ${result.duplicates} 条 · 忽略 ${result.ignored} 条`:'已重置模拟收件');
  }catch(e){session.receipt={error:e.message,retry:action};}
  finally{
    session.busy=false;
    if(request===session.version){
      render();
      $('[data-act="demo-event"][data-id="receive"]')?.focus({preventScroll:true});
    }
  }
}

export function requestDigest(){
  if(session.digestRun?.loading)return;
  if(personal())return show('生成跨群简报',`<p>将从 ${fmt(snapshot.date,true)} 的已筛选消息中选择原文，${browserMode?'在当前浏览器中按议题整理。':'在这台电脑上处理。'}原文可能含姓名、联系方式等个人信息。请确认你有权处理相关内容。</p><p class="quiet">${browserMode?'可按编号核对每条摘录，':'模型不可用时显示本机规则摘录，'}结果仅在当前页面保留。</p>`,false,btn('close','取消')+btn('confirm-digest','确认生成','spark','','primary'));
  return generateDigest();
}

export async function generateDigest(){
  if(session.digestRun?.loading||!snapshot.brief.topics.length)return;
  const job=session.digestRun={loading:true};
  render();
  try{
    const data=await api('/api/digest',{space:session.space,date:snapshot.date});
    if(session.digestRun!==job)return;
    session.digestRun=checkDigest(data,snapshot,messageById);
  }catch(e){
    if(session.digestRun!==job)return;
    session.digestRun={error:e.message};
  }
  if(session.page==='brief'){
    // Keep open dialogs, keyboard focus and scroll position intact.
    const box=$('#digest');
    if(box)box.innerHTML=digestPanel();
    const button=$('.brief-tools [data-act="digest"]');
    if(button){button.disabled=false;button.innerHTML=icon('spark',16)+'重新生成简报';}
    toast(session.digestRun.error||'跨群简报已生成');
  }
}

export function dismissDigest(){
  session.digestRun=null;
  render();
  $('.brief-tools [data-act="digest"]')?.focus({preventScroll:true});
}
