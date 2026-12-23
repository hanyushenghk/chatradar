export async function api(path,payload) {
  const mediaImport=path==='/api/import'&&payload?.files?.some(f=>f.audio||f.image);
  const ctrl=new AbortController(),timeout=setTimeout(()=>ctrl.abort(),mediaImport?720000:path==='/api/digest'?150000:path==='/api/ai'?90000:60000);
  try{
    let res=await fetch(path,{headers:{'X-ChatRadar':'1','Content-Type':'application/json'},method:payload?'POST':'GET',body:payload?JSON.stringify(payload):undefined,signal:ctrl.signal});
    const data=await res.json();
    if(!res.ok) throw Error(data.error||'本机服务异常');
    return data;
  }catch(e){
    if(mediaImport&&e.name==='AbortError')throw Error('等待本机识别超过 12 分钟，任务可能仍在处理。请先刷新查看简报，缺失的文件可分批重试。');
    if(e.name==='AbortError') throw Error('处理超时，请刷新检查后重试。');
    if(e instanceof TypeError) throw Error('无法连接本地服务，请检查 ChatRadar 是否已启动。');
    throw e;
  }finally{clearTimeout(timeout);}
}
export const fetchState=(sp,d)=>api('/api/state?space='+sp+(d?'&date='+encodeURIComponent(d):''));
