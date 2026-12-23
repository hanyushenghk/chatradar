// The static build sets the platform on <html>. Local Mac and Node tests stay unchanged.
export const browserMode=typeof document!=='undefined' && document.documentElement.dataset.platform==='browser';
export const browserPrivacy='聊天和附件由浏览器处理，不会上传。记录只保存在此浏览器的本站数据中，不跨设备同步。清除本站数据会删除记录。';
export const browserSchedule='页面打开时按设备时间整理前一天的记录。关闭后暂停，下次打开时补最近一期。';

// The snapshot and all three indexes are replaced together on each refresh.
export let snapshot;
export let messageById = new Map();
export let topicById = new Map();
export let groupMessages = new Map();

// Only the choice of space survives a reload. Chat content stays out of localStorage.
export const session = {
  page:'brief', filter:'all', viewGroup:'', query:'', cap:30,
  busy:false, editing:false, version:0, space:'demo', allowNotify:false,
  digestRun:null, receipt:null, dialogData:null
};
export const priorityViews = new Map();

try {session.space=localStorage.getItem('chatradar-space')==='personal'?'personal':'demo';}catch{}

export function selectPage(page, viewGroup='') {
  Object.assign(session,{page, viewGroup, editing:false, query:'', cap:30, filter:'all'});
}

export const modern=()=>typeof snapshot.demoActive==='boolean'||!!snapshot.intake;
export const personal=()=>snapshot.space==='personal', followed=t=>snapshot.prefs.following.includes(t.id), relevant=t=>followed(t)||t.hits.length;
export const openTasks=()=>snapshot.brief.tasks.filter(t=>!snapshot.prefs.done.includes(t.id));

export function sourcesChanged(previous, next) {
  return !previous || previous.space!==next.space || previous.date!==next.date ||
    previous.today!==next.today || previous.lastImport!==next.lastImport ||
    previous.brief.count!==next.brief.count || previous.demoActive!==next.demoActive ||
    ['keywords','exclude','following'].some(key=>
      JSON.stringify(previous.prefs[key])!==JSON.stringify(next.prefs[key]));
}

export function setState(data){
  if(sourcesChanged(snapshot,data)){
    session.digestRun=null;
    session.receipt=null;
    priorityViews.clear();
  }
  snapshot=data;session.space=snapshot.space;
  try { localStorage.setItem('chatradar-space',session.space) }catch{}
  messageById=new Map(snapshot.messages.map(m=>[m.id,m]));
  topicById=new Map([...snapshot.brief.topics,...(snapshot.brief.dormant||[])].map(t=>[t.id,t]));
  groupMessages=new Map();
  for(const m of snapshot.messages){
    if(!groupMessages.has(m.group))groupMessages.set(m.group,[]);
    groupMessages.get(m.group).push(m);
  }
}
