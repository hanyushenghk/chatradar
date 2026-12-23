import { session, snapshot, messageById, selectPage, browserMode } from './state.js';
import { api } from './api.js';
import { render } from './shell.js';
import { mutate, load, boot } from './sync.js';
import { $, root, modal, btn, toast } from './components.js';
import { close, show, chooseSpace, showCalendar, showKeywords } from './dialog.js';
import { context } from './messages.js';
import { demoEvent, requestDigest, generateDigest, dismissDigest } from './digest.js';
import { updateImportant } from './important.js';
import { download, showDigestSources } from './reports.js';
import { rerenderDialog, showTopic, summarizeTopic } from './topics.js';
import { detectModel } from './settings.js';
import { importDialog, removeFile } from './import-dialog.js';

function toggle(list,id){return list.includes(id)?list.filter(x=>x!==id):[...list,id];}

export async function navigate(name,group=''){
  if(modal.open)close();
  if(name==='reports'&&snapshot.date!==snapshot.today)await load(snapshot.today);
  selectPage(name,group);
  render();window.scrollTo(0,0);if(session.page==='search')$('#q')?.focus();
}

async function clearSpace(){
  session.busy=true;
  try{
    await api('/api/clear',{space:'personal',confirm:true});
    session.allowNotify=false;
    close();
    await load('','personal',true);
    toast('我的空间已清空');
  }finally{session.busy=false;}
}

export async function action(a,id,el){
  if(session.busy)return;
  switch(a){
    case 'important-filter':case 'important-more':case 'important-less':return updateImportant(a,id,el);
    case 'important-context':{
      const key=el.closest('.important').dataset.key;
      session.dialogData=key==='current'?null:{reportDate:key};
      return context(id);
    }
    case 'demo-event':return demoEvent(id,el);
    case 'digest':return requestDigest();
    case 'confirm-digest':close();return generateDigest();
    case 'digest-source':case 'report-source':return showDigestSources(id);
    case 'dismiss-digest':return dismissDigest();
    case 'model-status':return detectModel();
    case 'nav':return navigate(id);
    case 'group':return navigate('search',id);
    case 'menu':root.classList.toggle('expanded');if(root.classList.contains('expanded'))$('.wordmark').focus();return;
    case 'refresh':return load(snapshot.date);
    case 'retry':return boot();
    case 'tab':session.filter=id;session.cap=30;render();return;
    case 'more':session.cap+=30;render();return;
    case 'export':return download();
    case 'close':return close();
    case 'space':return chooseSpace();
    case 'switch':close();session.allowNotify=false;return load('',id,true);
    case 'calendar':return showCalendar();
    case 'day':
      if(modal.open)close();
      if(session.page==='reports')return load(id,session.space,true);
      session.cap=30;return load(id);
    case 'topic':case 'history':return showTopic(id,a,session.dialogData?.id===id?session.dialogData.day:'');
    case 'evidence':return showTopic(session.dialogData.id,'topic',id);
    case 'evidence-more':return showTopic(session.dialogData.id,'topic',session.dialogData.day,session.dialogData.limit+40);
    case 'context':return context(id);
    case 'return-topic':return rerenderDialog();
    case 'copy':
      try{await navigator.clipboard.writeText(messageById.get(id).text);el.textContent='已复制';}
      catch{throw Error('无法访问剪贴板，请选中原文复制。');}return;
    case 'follow':{
      const on=snapshot.prefs.following.includes(id);
      return mutate({following:toggle(snapshot.prefs.following,id)},()=>{
        if(modal.open)rerenderDialog();
        else toast(on?'已取消星标关注':'已关注，下次有新进展时会排在前面');
      });
    }
    case 'done':{
      const already=snapshot.prefs.done.includes(id);
      return mutate({done:toggle(snapshot.prefs.done,id)},()=>toast(already?'已恢复待办':'已完成，可在待办清单中恢复'));
    }
    case 'keywords':return showKeywords();
    case 'import':return importDialog();
    case 'remove':return removeFile(id);
    case 'clear':return show('确认清空我的空间？',browserMode?'<p>此浏览器中「我的空间」的记录、摘要、待办、偏好和日报将被删除，定时日报也会关闭。原始文件和已下载的简报将保留。</p>':'<p>聊天记录、摘要、待办、偏好和日报将从应用内移除，定时日报与自动收件会关闭。原始文件和已下载的简报将保留，重新启用自动收件会再次导入目录中的文件。</p>',false,btn('close','取消')+btn('confirm-clear','确认清空','trash','','primary dangerfill'));
    case 'confirm-clear':return clearSpace();
    case 'ai':return summarizeTopic(el);
  }
}
