import { session, snapshot, messageById, personal, browserMode, browserSchedule } from './state.js';
import { icon } from './icons.js';
import { btn, empty } from './components.js';
import { esc, fmt, stamp, weekday } from './format.js';
import { show } from './dialog.js';
import { importantPanel } from './important.js';
import { mediaNote, msgRow } from './messages.js';
import { sourceFor, staleSources, supplementedHint, briefText } from './reports-model.js';

function reportDigest(r){
  const d=r.digest;
  if(r.digestPending)return `<p class="report-note" role="status">${icon('clock',16)}正在本机生成跨群简报，可先阅读下方议题。</p>`;
  if(r.digestError)return `<p class="report-note" role="status">${icon('info',16)}${esc(r.digestError)} 本期保留规则摘录。</p>`;
  if(!d)return '';
  if(!['model','extract'].includes(d.mode)||!d.summary)return '<p class="quiet">本期跨群简报不可用，仍可阅读下方议题。</p>';
  const ids=Array.isArray(d.ids)?d.ids:[];
  const stale=staleSources(r);
  const available=ids.filter(id=>sourceFor(id,r.date,stale,messageById).msg);
  const missing=ids.length-available.length;
  const changed=ids.filter(id=>stale.has(id)).length;
  return `<section class="digest-result report-digest" aria-label="日报跨群简报">
    <div class="widgettitle">${icon('spark',16)}<b>跨群简报</b><span class="badge ${d.mode==='model'?'news':'update'}">${d.mode==='model'?'本机 AI · '+esc(d.provider):'本地规则摘录'}</span></div>
    <p class="digest-content">${esc(d.summary)}</p>${mediaNote(available)}
    ${d.reason?`<div class="digest-reason">${icon('info',15)}<span>${esc(d.reason)}</span></div>`:''}
    <footer><span>覆盖 ${esc(d.groups)} 个群 · 取样 ${ids.length} / ${esc(d.total)} 条可用消息</span>
    ${ids.length?btn('report-source','核对原文','arrow',r.date,'link'):'该日原文不可用'}</footer>
    ${missing?`<small>${missing} 条原文已不可用${changed?'。'+changed+' 条'+supplementedHint:personal()?'':'，演示数据会按日期更新'}。</small>`:''}
    </section>`;
}

export function reportsPage(){
  const p=snapshot.prefs;
  return `<div class="narrow"><div class="panel block"><div class="widgettitle">${icon('clock')}<h3>${p.schedule?'每天 '+p.time+' 收取简报':'尚未开启定时简报'}</h3>${btn('nav','设置','settings','settings','link end')}</div>
  <p class="quiet">${browserMode?browserSchedule:'本机服务运行时，按电脑时间整理前一天的已导入内容。'}${p.autoDigest&&p.schedule?'新一期日报会自动附上跨群简报。':''}下方为生成时的记录，点开日期查看补录后的最新简报。</p></div>
  ${snapshot.reports.map(r=>`<section class="panel block"><div class="widgettitle"><h3>${fmt(r.date,true)} · ${weekday(r.date)}</h3>${btn('day','查看简报','arrow',r.date,'link end')}</div>
  <small>${stamp(r.created)} 生成 · ${r.count} 条消息 · ${r.topics.length} 个议题</small>
  ${importantPanel(r)}${reportDigest(r)}
  ${r.topics.length?r.topics.slice(0,10).map((s,i)=>`<h4>${esc(s)}</h4><p>${esc(r.extracts?.[i]||'')}</p>`).join(''):'<p class="quiet">本期没有可展示的议题，请检查导入范围与排除词。</p>'}</section>`).join('')||empty('还没有日报记录',browserMode?(p.schedule?'下一期日报将在设定时间后打开页面时生成。':'在偏好设置中开启定时日报。'):'在偏好设置中打开定时简报，服务运行时自动生成。')}</div>`;
}

export function showDigestSources(reportDate=''){
  const day=reportDate||snapshot.date;
  const report=reportDate&&snapshot.reports.find(r=>r.date===reportDate);
  const d=reportDate?report?.digest:session.digestRun;
  if(!Array.isArray(d?.ids))return;
  const stale=staleSources(report);
  session.dialogData={digest:true,reportDate};
  const rows=d.ids.map((id,i)=>{
    const {msg}=sourceFor(id,day,stale,messageById);
    if(msg)return msgRow(msg,i+1);
    // Keep the original citation numbering even if older demo sources have rotated out.
    const note=stale.has(id)?supplementedHint:'原文不可用'+(personal()?'，本机未找到对应消息':'，演示数据会按日期更新');
    return `<div class="missing-source"><span class="source-number">${i+1}</span>${note}</div>`;
  });
  show('简报来源',`<p class="quiet">${fmt(day,true)} · 共 ${d.ids.length} 条。下方序号对应简报引用，点击原文核对上下文。</p>
    <div class="evidence digest-sources">${rows.join('')}</div>`,true);
}

export function download() {
  const text=briefText(snapshot,messageById);
  const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}));
  a.download='ChatRadar-'+session.space+'-'+snapshot.date+'.txt';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
