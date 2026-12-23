import { snapshot, session, personal } from './state.js';
import { toast } from './components.js';
import { close } from './dialog.js';
import { mutate } from './sync.js';

function terms(s){return [...new Set(s.split(/[，、,\n；;]+/).map(x=>x.trim()).filter(Boolean))];}

export function saveKeywords(fd){
  return mutate({keywords:terms(fd.get('keywords')),exclude:terms(fd.get('exclude'))},()=>{
    close();
    toast('偏好已更新');
  });
}

export async function saveSettings(fd){
  let msg='设置已保存';
  session.allowNotify=false;
  if(fd.has('notify')){
    if(Notification.permission==='default')await Notification.requestPermission();
    session.allowNotify=Notification.permission==='granted';
    if(!session.allowNotify)msg='浏览器未授权通知，其他设置已保存';
  }
  const patch={time:fd.get('time'),schedule:fd.has('schedule'),watch:personal()&&fd.has('watch')};
  if(personal()&&typeof snapshot.prefs.watchAudio==='boolean')patch.watchAudio=patch.watch&&fd.has('watchAudio');
  if(personal()&&typeof snapshot.prefs.watchImage==='boolean')patch.watchImage=patch.watch&&fd.has('watchImage');
  if(typeof snapshot.prefs.autoDigest==='boolean'){
    patch.autoDigest=patch.schedule&&fd.has('autoDigest');
    if(personal()&&patch.autoDigest&&!snapshot.prefs.autoDigest&&!fd.has('autoDigestConsent'))
      throw Error('请确认有权在本机自动处理群消息并保存摘要。');
  }
  if(personal()&&snapshot.intake?.configured&&snapshot.intake.enabled!==fd.has('receive')){
    patch.receive=fd.has('receive');
    if(patch.receive&&!fd.has('receiveConsent'))throw Error('开启企业群收件前，请确认已获得授权。');
  }
  return mutate(patch,()=>{session.editing=false;toast(msg);});
}
