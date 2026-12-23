// The server snapshot and all three indexes are replaced together on each refresh.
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
