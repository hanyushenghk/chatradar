// The browser edition retains the API's request shapes but uses a same-origin
// Web Worker. No chat, settings or credentials are sent over HTTP.
let engine;
let serial=0;
const pending=new Map();

function reset(){
  engine?.terminate();
  engine=undefined;
  for(const {reject,timer} of pending.values()){
    clearTimeout(timer);
    reject(Error('本地处理引擎没有启动或处理超时，请检查网络、可用内存及浏览器版本后重试。'));
  }
  pending.clear();
}

function dispatch(request){
  if(!engine){
    engine=new Worker(new URL('./worker.js',import.meta.url),{type:'module'});
    engine.onmessage=({data})=>{
      if(data.failed){reset();return;}
      const call=pending.get(data.id);
      if(!call)return;
      pending.delete(data.id);
      clearTimeout(call.timer);
      if(data.result.error)call.reject(Error(data.result.error));
      else call.resolve(data.result);
    };
    engine.onerror=engine.onmessageerror=reset;
  }
  return new Promise((resolve,reject)=>{
    const id=++serial;
    pending.set(id,{resolve,reject,timer:setTimeout(reset,180000)});
    engine.postMessage({id,request});
  });
}

function openStore(){
  return new Promise((resolve,reject)=>{
    const req=indexedDB.open('chatradar-local',1);
    req.onupgradeneeded=()=>req.result.createObjectStore('spaces');
    req.onerror=req.onblocked=()=>reject(Error('无法使用浏览器存储，请允许本站保存数据并关闭旧标签后重试。'));
    req.onsuccess=()=>resolve(req.result);
  });
}

// Compare revisions in a single read/write transaction. An import can spend
// minutes decoding media. It must never undo a clear or overwrite another tab.
function transaction(db,revision,writes){
  return new Promise((resolve,reject)=>{
    const tx=db.transaction('spaces',writes?'readwrite':'readonly');
    const store=tx.objectStore('spaces');
    let record, conflict=false;
    const read=store.get('v1');
    read.onsuccess=()=>{
      record=read.result || {revision:0,snapshots:{}};
      if(!writes)return;
      if(record.revision!==revision){conflict=true;tx.abort();return;}
      store.put({revision:revision+1,snapshots:{...record.snapshots,...writes}},'v1');
    };
    tx.oncomplete=()=>resolve(record);
    tx.onabort=()=>reject(Error(conflict?'另一个标签页已更新资料。请刷新后重试。':
      '浏览器未能保存资料，请检查可用空间和站点存储权限。'));
  });
}

function localTime(){
  const d=new Date();
  return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,-1);
}

async function readMedia(jobs){
  const output=Object.create(null);
  const deadline=Date.now()+540000;
  const {recognize}=await import('./media.js');
  for(const job of jobs){
    if(Date.now()>deadline)break;
    try {output[job.key]=await recognize(job);}
    catch{output[job.key]='';}
    finally{job.base64='';}
  }
  return output;
}

async function run(path,payload){
  if(path==='/api/recognizers'){
    return {audio:{ready:!!window.OfflineAudioContext && !!window.WebAssembly,provider:'Whisper Tiny',reason:'浏览器不支持音频解码'},
            image:{ready:!!window.createImageBitmap && !!window.WebAssembly,provider:'Tesseract',reason:'需要支持 WebAssembly 的浏览器'}};
  }
  const db=await openStore();
  try{
    const {snapshots,revision}=await transaction(db);
    const request={path,payload,snapshots,now:localTime(),media:null};
    let result=await dispatch(request);
    if(result.jobs){
      request.media=await readMedia(result.jobs);
      result=await dispatch(request);
    }
    if(Object.keys(result.writes||{}).length){
      await transaction(db,revision,result.writes);
    }
    return result.data;
  }finally{db.close();}
}

// Keep polling and normal edits ordered inside this tab.
let tail=Promise.resolve();
export function api(path,payload=null){
  const task=tail.then(()=>run(path,payload));
  tail=task.catch(()=>{});
  return task;
}
export const fetchState=(space,day)=>api('/api/state?space='+space+(day?'&date='+encodeURIComponent(day):''));
