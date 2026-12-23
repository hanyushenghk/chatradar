import { api } from './api.js';
import { snapshot, session, personal, modern, browserMode, browserSchedule, browserPrivacy } from './state.js';
import { icon } from './icons.js';
import { $, act, btn, resultLine } from './components.js';
import { esc, stamp } from './format.js';

let modelStatus=null;

function switcher(name,checked,title,desc,disabled=false){
  return `<label class="switcher"><span><b>${esc(title)}</b><small>${esc(desc)}</small></span><input name="${name}" type="checkbox" ${checked?'checked':''} ${disabled?'disabled':''}></label>`;
}

function autoDigestSettings(p){
  if(typeof p.autoDigest!=='boolean')return '';
  return switcher('autoDigest',p.schedule&&p.autoDigest,'自动附上跨群简报',
    browserMode?'按议题摘录原话并保留引用编号。已生成的日报保持不变。':'需开启定时日报。本机模型处理筛选后的部分消息，结果随新日报保存在本机，不修改已生成的日报。模型不可用时保留规则摘录。',!p.schedule)+
    (personal()?'<label id="auto-digest-ok" class="consent" hidden><input type="checkbox" name="autoDigestConsent">我已获得授权，同意在本机自动处理群消息并随日报保存摘要</label>':'');
}

function intakeSettings(){
  if(!personal())return `<div class="intake-settings"><b>WhatsApp Business 模拟收件</b>
    <p class="quiet">演示空间只接收虚构事件。切到我的空间可查看企业授权群的收件设置。</p></div>`;
  const intake=snapshot.intake;
  if(!intake)return '';
  const status=!intake.configured?'未配置':!intake.enabled?'接收已关闭':intake.lastAt?'已启用':'已启用，等待首条消息';
  return `<div class="intake-settings"><div class="widgettitle"><b>WhatsApp Business</b><span class="badge ${intake.enabled?'news':'update'}">${status}</span></div>
    <p class="quiet">仅接收已授权企业群的文字。个人账号已有群请继续导入聊天文件。${intake.lastAt?'上次接收于 '+esc(stamp(intake.lastAt))+'。':''}</p>
    ${intake.configured?switcher('receive',intake.enabled,'接收企业群消息','仅允许已配置的群。关闭后保留已有记录，暂停期间可能错过消息。'):
      '<p class="quiet">需在服务端配置企业账号、号码、允许的群和回调凭据，重启服务后才可开启。</p>'}
    <label id="receive-ok" class="consent" hidden><input type="checkbox" name="receiveConsent">我确认已获得处理这些群消息的授权</label>
    </div>`;
}

function intakeControls(p){
  return `${personal()?switcher('watch',p.watch,'自动接收文件','仅在服务运行时检查数据目录下的 inbox 文件夹，包含之前已放入的文件。仅放入有权处理的聊天导出，原文件保留。默认位置为 chatradar/.local/inbox/。请在日报时间前完成导入。'):'<p class="quiet">切换到我的空间后可开启目录收件。</p>'}
  ${personal()&&typeof p.watchAudio==='boolean'?switcher('watchAudio',p.watch&&p.watchAudio,'自动转写收件语音','需开启自动接收文件。只在本机转写收件目录中新 ZIP 的语音，每条不超过 180 秒。已导入的文件如需转写，请手动重新导入。',!p.watch):''}
  ${personal()&&typeof p.watchImage==='boolean'?switcher('watchImage',p.watch&&p.watchImage,'自动识别收件图片','在本机提取收件目录中新 ZIP 的图片文字。已导入的文件需手动重新导入。请对照订单或收据原图核对金额。',!p.watch):''}
  ${modern()?intakeSettings():''}`;
}

function modelText(){
  const m=modelStatus;
  if(!m)return '尚未检测。可在本机检查可用模型，不会发送聊天记录。';
  if(m.loading)return '正在检测本机模型…';
  if(m.error)return esc(m.error);
  const provider=m.provider?' · '+esc(m.provider):'';
  return (m.ready?'可用':'暂不可用')+provider+(m.reason?'。'+esc(m.reason):'');
}

function modelSettings(){
  return `<section class="panel block model-settings"><div class="widgettitle">${icon('spark')}<h3>本机模型</h3>
    <button type="button" class="link end" ${act('model-status')} ${modelStatus?.loading?'disabled':''}>${icon('refresh',15)}${modelStatus?'重新检测':'检测模型'}</button></div>
    <p class="quiet" id="model-state" role="status">${modelText()}</p>
    <p>可手动生成当日跨群简报。${typeof snapshot.prefs.autoDigest==='boolean'?'也可在下方启用自动摘要。':''}模型不可用时，简报会保留本地规则摘录。</p></section>`;
}

export async function detectModel(){
  if(modelStatus?.loading)return;
  modelStatus={loading:true};
  const update=()=>{
    const output=$('#model-state'),button=$('[data-act="model-status"]');
    if(!output||!button)return;
    output.innerHTML=modelText();
    button.disabled=!!modelStatus.loading;
    button.innerHTML=icon('refresh',15)+(button.disabled?'检测中…':'重新检测');
  };
  update();
  try{
    const data=await api('/api/model-status');
    if(typeof data.ready!=='boolean')throw Error('无法确认模型状态，请重新检测。');
    modelStatus=data;
  }catch(e){modelStatus={error:e.message};}
  update();
}

export function settingsPage(){
  const p=snapshot.prefs;
  return `<div class="narrow">
  <section class="panel block"><div class="widgettitle">${icon('layers')}<h3>${personal()?'我的空间':'演示空间'}</h3>${btn('space','切换空间','swap','','link end')}</div><p class="quiet">${personal()?'最近导入 '+stamp(snapshot.lastImport):'此空间只使用虚构对话。个人导入与这里的设置分开保存。'}</p>
  <div class="widgettitle"><h3>兴趣与过滤</h3>${btn('keywords','编辑','pencil','','link end')}</div><p class="quiet">关注词 · ${esc(p.keywords.join('、')||'无')}<br>排除词 · ${esc(p.exclude.join('、')||'无')}</p></section>
  ${modern()&&!browserMode?modelSettings():''}
  <form id="settings" class="panel block"><div class="widgettitle">${icon('bell')}<h3>接收简报</h3></div>
  ${switcher('schedule',p.schedule,'定时生成站内日报',browserMode?browserSchedule+'保留最近 90 期。':'按电脑时间生成前一天的日报，保留最近 90 期。服务离线时暂停，重启后补最近一期。')}
  <label class="switcher"><b>每日送达时间</b><input type="time" name="time" value="${esc(p.time)}" required></label>
  ${autoDigestSettings(p)}
  ${('Notification' in window)?switcher('notify',session.allowNotify,'浏览器提醒','开启后仅本标签页打开时提示新日报，不在通知中显示正文。'):''}
  ${browserMode?'':intakeControls(p)}
  <button class="primary" type="submit">保存设置</button></form>
  ${!browserMode&&snapshot.inbox.length?`<section class="panel block"><div class="widgettitle"><h3>最近自动收件</h3>${btn('refresh','刷新','refresh','','link end')}</div>${snapshot.inbox.map(resultLine).join('')}</section>`:''}
  <section class="panel block"><div class="widgettitle">${icon('shield')}<h3>${browserMode?'浏览器数据':'本机数据'}</h3></div>
  ${browserMode?`<p>${browserPrivacy} 请保留原始导出文件，并仅在可信设备上使用。</p>`:`<p>默认用本地规则提取原话。${snapshot.aiEnabled?'可在议题详情手动调用本机模型。':''}记录以明文保存在此电脑。请仅在可信电脑上处理已获授权的对话。</p>`}
  ${personal()?btn('clear','清空我的空间','trash','','secondary danger'):''}</section></div>`;
}

export function changeSettings(input){
  if(input.name==='watch'){
    for(const field of document.querySelectorAll('[name="watchAudio"],[name="watchImage"]')){
      if(!(field instanceof HTMLInputElement))continue;
      field.disabled=!input.checked;
      if(field.disabled)field.checked=false;
    }
  }
  const auto=$('[name="autoDigest"]');
  if(auto&&['schedule','autoDigest'].includes(input.name)){
    auto.disabled=!$('[name="schedule"]').checked;
    if(auto.disabled)auto.checked=false;
    const consent=$('[name="autoDigestConsent"]');
    if(consent){
      consent.required=auto.checked&&!snapshot.prefs.autoDigest;
      consent.checked=false;
      $('#auto-digest-ok').hidden=!consent.required;
    }
  }
  if(input.name==='receive'&&$('#receive-ok')){
    const ask=input.checked&&!snapshot.intake.enabled;
    $('#receive-ok').hidden=!ask;
    const check=$('[name="receiveConsent"]');
    check.required=ask;check.checked=false;
  }
}
