import { messageOrigin, mediaSummary } from './messages-model.js';
import { stamp } from './format.js';

export const importance=['商机','报价','付款','截止日期','需回复'];
export const supplementedHint='原文已补充识别，请查看当日最新简报';
export const staleSources=record=>new Set(record?.staleIds||[]);

// A saved report can outlive an original or point to a message updated by OCR.
// Its numbered citations must not expose a newer or different day's content.
export function sourceFor(id, day, staleIds, messages){
  const stale=staleIds.has(id);
  const message=stale?null:messages.get(id);
  const msg=message?.at.slice(0,10)===day?message:null;
  return {id, stale, msg};
}

export function importantItems(record, day, messages){
  if(!Array.isArray(record.important))return [];
  const staleIds=staleSources(record);
  return record.important.map(({id,kinds})=>({
    ...sourceFor(id,day,staleIds,messages),
    kinds:importance.filter(kind=>kinds.includes(kind))
  }));
}

export function checkDigest(data, snapshot, messageById){
  const allowed=new Set(snapshot.brief.topics.flatMap(t=>t.ids));
  if(!['model','extract'].includes(data.mode)||typeof data.summary!=='string'||!data.summary.trim()||
      !Array.isArray(data.ids)||!data.ids.length||!data.ids.every(id=>allowed.has(id)&&messageById.get(id)?.at.startsWith(snapshot.date))||
      !Number.isSafeInteger(data.groups)||!Number.isSafeInteger(data.total)||data.total<data.ids.length)
    throw Error('生成结果缺少有效的当日来源，请刷新后重试。');
  return data;
}

export function digestChanged(data,snapshot){
  return data.reports.some((r,i)=>{
    const previous=snapshot.reports[i];
    return !!r.digestPending!==!!previous?.digestPending||!!r.digest!==!!previous?.digest||
      r.digestError!==previous?.digestError||JSON.stringify(r.staleIds)!==JSON.stringify(previous?.staleIds);
  });
}

export function briefText(snapshot,messageById){
  const b=snapshot.brief;
  return [`ChatRadar · ${snapshot.date} · ${snapshot.space==='personal'?'我的空间':'虚构演示'}`,
    `${b.groups.length} 个群聊 · ${b.count} 条消息 · 本机规则摘录`,'',
    '重要消息 · 按原话标记，请核对状态',
    ...importantItems(b,snapshot.date,messageById).map(({kinds,msg,stale})=>msg?
      `【${kinds.join('、')}】${msg.group} · ${msg.sender} · ${stamp(msg.at)}${messageOrigin(msg)}\n${msg.text}`:stale?supplementedHint:'原文不可用'),
    b.important?.length?'':'未识别到重要消息。','全部议题',
    ...b.topics.map(t=>[t.title,t.summary,`来源 · ${t.groups.join('、')} · ${t.ids.length} 条消息`,mediaSummary(t.ids,messageById)].join('\n')),
    '群聊概览',...b.groups.map(g=>g.name+' · '+g.count+' 条 · '+g.summary),'','待办清单',
    ...b.tasks.map(t=>(snapshot.prefs.done.includes(t.id)?'[x] ':'[ ] ')+t.text+' · '+t.group+messageOrigin(messageById.get(t.id)))].join('\n');
}
