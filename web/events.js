import { session } from './state.js';
import { $, root, modal, error } from './components.js';
import { close } from './dialog.js';
import { action, navigate } from './actions.js';
import { saveKeywords, saveSettings } from './settings-form.js';
import { rememberImportant } from './important.js';
import { matches } from './messages.js';
import { changeSettings } from './settings.js';
import { bindFileDrops, submitImport, editImport, changeImport } from './import-dialog.js';

async function submit(f){
  if(session.busy)return;
  const fd=new FormData(f);
  if(f.id==='dateform')return action('day',fd.get('date'));
  if(f.id==='importform')return submitImport(f);
  if(f.id==='keywords')return saveKeywords(fd);
  if(f.id==='settings')return saveSettings(fd);
}

export function bindEvents(){
  document.addEventListener('click',e=>{
    if(!(e.target instanceof Element))return;
    const el=e.target.closest('[data-act]');
    if(el instanceof HTMLElement){e.preventDefault();action(el.dataset.act,el.dataset.id,el).catch(error);}
    else if(e.target===modal&&!session.busy){const b=modal.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)close();}
  });
  document.addEventListener('submit',e=>{e.preventDefault();submit(e.target).catch(error);});
  root.addEventListener('toggle',rememberImportant,true);
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape'&&!modal.open)root.classList.remove('expanded');
    if((e.ctrlKey||e.metaKey)&&e.key==='k'&&!modal.open&&!session.busy){e.preventDefault();navigate('search').catch(error);}
  });
  modal.addEventListener('cancel',e=>{e.preventDefault();if(!session.busy)close();});
  document.addEventListener('input',e=>{
    if(!(e.target instanceof Element))return;
    if(e.target instanceof HTMLInputElement&&e.target.id==='q'){session.query=e.target.value;session.cap=30;$('#matches').innerHTML=matches();}
    editImport(e.target);
    if(e.target.closest('#settings'))session.editing=true;
  });
  document.addEventListener('change',e=>{
    if(!(e.target instanceof Element))return;
    if(e.target.closest('#importform'))changeImport(e.target);
    if(e.target.closest('#settings'))changeSettings(e.target);
  });
  bindFileDrops();
}
