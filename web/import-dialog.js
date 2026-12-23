import { api } from './api.js';
import { $, modal, btn, ib, resultLine, error } from './components.js';
import { esc, num } from './format.js';
import { session, snapshot, browserMode, browserPrivacy } from './state.js';
import { icon } from './icons.js';
import { load } from './sync.js';
import { show } from './dialog.js';
import { renderDateChoices, previewDates } from './import-dates.js';
import { audioExtensions, imageExtensions, audioLanguages, dateOrders, attachmentType, importFiles, importStatus } from './import-model.js';

let pending=[];
let bufferTimer;

function clearImportBuffers(){
  clearTimeout(bufferTimer);
  for(const item of pending)delete item.data;
}

function resetImport(){
  clearImportBuffers();
  pending=[];
}

export function importDialog(){
  const intro=browserMode?
    `<p>导入 WhatsApp 聊天 TXT 或含附件的 ZIP。<a class="link" href="/sample.zip" download="ChatRadar-sample.zip">下载模拟群聊 ZIP</a></p>
    <p class="quiet">${browserPrivacy}</p>`:
    '<p>从 WhatsApp 导出 TXT 或 ZIP，保存到本机的「我的空间」。要识别附件，请导出含媒体的 ZIP，或单独选择语音、图片。</p>';
  show('导入聊天',`${intro}
  <form id="importform"><label class="drop" id="drop">${icon('upload',27)}<b>选择文件，或拖放到这里</b>
  <small>每批至多 20 份 · 合计 34 MiB · 单份上限 8 MiB</small>
  <input id="files" type="file" accept=".txt,.zip,.${audioExtensions.concat(imageExtensions).join(',.')}" multiple aria-label="选择聊天文件"></label>
  <div id="pending"></div>
  <label class="field">日期顺序<select name="order"><option value="auto">自动识别（有歧义时逐份确认）</option>${Object.entries(dateOrders).map(([value,label])=>`<option value="${value}">${label}</option>`).join('')}</select></label>
  <section id="date-choices" aria-labelledby="date-check-title" hidden></section>
  ${browserMode?'<p class="quiet">首次识别需下载较大的模型文件，建议连接 Wi-Fi。支持的格式取决于浏览器，识别较慢时请保持页面打开。</p>':''}
  <div class="media-options">
    <label class="switcher"><span><b>语音转文字</b><small>每条不超过 180 秒。${browserMode?'建议使用 OPUS、WAV 或 MP3。':'支持 '+audioExtensions.join('、').toUpperCase()+'。'}</small></span>
      <input name="audio" type="checkbox" aria-label="语音转文字" aria-controls="audio-options media-options"></label>
    <label class="switcher"><span><b>图片识别</b><small>自动提取截图、订单和收据的中英文。${browserMode?'建议使用 PNG 或 JPG。':'支持 '+imageExtensions.join('、').toUpperCase()+'。'}</small></span>
      <input name="image" type="checkbox" aria-label="图片识别" aria-controls="image-status media-options"></label>
    <div id="media-options" hidden>
      <small role="status" id="audio-status" hidden></small>
      <small role="status" id="image-status" hidden></small>
      <div class="media-fields">
        <label class="field" id="audio-options" hidden>语音语言<select name="language">${Object.entries(audioLanguages).map(([id,label])=>`<option value="${id}">${label}</option>`).join('')}</select></label>
        <label class="field">独立附件日期<input name="mediaDate" type="date" required disabled value="${esc(snapshot.today)}"></label>
      </div>
      <small>仅在本机识别，每批最多 40 个附件。独立附件默认归入「附件导入」群，ZIP 里的附件按聊天时间归档。识别文字会进入简报，请核对原件和金额。</small>
    </div>
  </div>
  <small id="media-required" role="status" hidden></small>
  <label class="consent"><input type="checkbox" name="consent" required>我有权在${browserMode?'此浏览器中':'这台电脑上'}处理所选聊天记录和附件</label>
  <div id="import-progress" role="status" hidden></div>
  <button type="submit" class="primary" id="importgo" disabled>开始导入</button></form>
  <p class="quiet">同名群会归并。不同群请填写不同的名称。不会自动读取 WhatsApp${browserMode?'，请手动导入新聊天':'，偏好设置中可启用本机收件目录'}。</p>`,false,'',resetImport);
}

async function mediaSettings(input){
  const {name,checked}=input,{audio,image,mediaDate}=input.form.elements;
  const status=$('#'+name+'-status'),label=name==='audio'?'语音':'图片';
  status.hidden=!checked;
  $('#audio-options').hidden=!audio.checked;
  $('#media-options').hidden=mediaDate.disabled=!audio.checked&&!image.checked;
  checkImport();
  if(!checked)return;
  status.textContent=browserMode?'正在检查识别支持…':'正在检查本机'+label+'服务…';
  try{
    const provider=(await api('/api/recognizers'))[name];
    if(browserMode){
      status.textContent=provider?.ready?'导入时在浏览器内识别'+label+'。':(provider?.reason||'当前浏览器无法识别，请关闭此选项或更换浏览器。');
      return;
    }
    status.textContent=provider?.ready?'本机'+label+'服务可用'+(provider.provider?' · '+provider.provider:''):
      (provider?.reason||'未检测到本机'+label+'服务。')+' 请先配置服务，或关闭该选项。';
  }catch{status.textContent=browserMode?'无法确认此浏览器能否识别，请检查导入结果。':'暂时无法确认本机'+label+'服务状态，请在导入后检查识别结果。';}
}

function addFiles(files){
  if(!$('#pending')||session.busy)return;
  if((pending.length&&files.length)||(!pending.length&&!files.length)){
    $('#importform').elements.consent.checked=false;
    clearImportBuffers();
  }
  for(const f of files)pending.push({file:f,group:''});
  $('#pending').innerHTML=pending.map((v,i)=>`<div class="uploadrow"><div><b>${esc(v.file.name)}</b><small>${num(Math.ceil(v.file.size/1024))} KiB</small></div>
  <input placeholder="${attachmentType(v.file)?'群名（默认附件导入）':'群名（默认自动识别）'}" aria-label="${esc(v.file.name)} 群名" maxlength="80" data-group="${i}" value="${esc(v.group)}">
  ${ib('remove','移除文件','close',String(i))}</div>`).join('');
  renderDateChoices(pending);
  checkImport();
}

export function removeFile(id){
  pending.splice(Number(id),1);
  addFiles([]);
}

function checkImport(){
  const {audio,image}=$('#importform').elements;
  const {missing,invalid,disabled}=importStatus(pending,{audio:audio.checked,image:image.checked});
  $('#media-required').hidden=!missing.length;
  $('#media-required').textContent='已选独立附件，请开启'+missing.join('和')+'或移除对应文件。';
  $('#importgo').disabled=disabled;
  $('#importgo').textContent=!$('#date-choices').hidden?'确认日期并导入':pending.length?'导入 '+pending.length+' 份文件':'开始导入';
  $('#modal-error').hidden=true;
  if(invalid)error(Error('每批最多 20 份文件、合计 34 MiB，请分批导入。'));
}

function readFile(file){
  return new Promise((resolve,reject)=>{
    const r=new FileReader();
    r.onload=()=>resolve(String(r.result).split(',')[1]||'');
    r.onerror=()=>reject(Error('不能读取文件，请重新选择。'));r.readAsDataURL(file);
  });
}

export async function submitImport(form){
  if(session.busy||!pending.length||$('#importgo').disabled)return;
  if(!form.elements.consent.checked)throw Error('请先确认处理权限。');
  const {order,language,mediaDate}=form.elements;
  const audio=form.elements.audio.checked,image=form.elements.image.checked;
  const media=audio||image,options=media?{mediaDate:mediaDate.value}:{};
  if(audio)Object.assign(options,{audio:true,language:language.value});
  if(image)options.image=true;
  const controls=[...modal.querySelectorAll('input:enabled,select:enabled,button:enabled')];
  const progress=$('#import-progress'),go=$('#importgo'),started=Date.now();
  let ticker,needsDates=false;
  session.busy=true;
  clearTimeout(bufferTimer);
  controls.forEach(el=>el.disabled=true);
  $('#modal-error').hidden=true;
  progress.hidden=false;
  progress.textContent='正在读取所选文件…';
  go.textContent='正在导入…';
  try {
    const items=[],results=[];
    for (const item of pending.slice()) {
      const file=item.file;
      if(file.size>8*1024*1024){results.push({name:file.name,error:'单个文件不能超过 8 MiB'});continue;}
      try{item.data??=await readFile(file);items.push(item);}
      catch(e){results.push({name:file.name,error:e.message});}
    }
    if(order.value==='auto'){
      progress.textContent='正在本机核对聊天日期…';
      needsDates=await previewDates(items);
      if(needsDates)return;
    }
    const files=importFiles(items,order.value,options);
    clearImportBuffers();
    progress.textContent=media?(browserMode?'正在加载所需模型并在浏览器中识别附件，可能需要几分钟。请保持此页面打开。':'正在本机解析聊天和识别附件，可能需要几分钟。请保持此页面打开。'):'正在解析聊天…';
    if(media)ticker=setInterval(()=>{go.textContent='正在导入 · 已用 '+Math.floor((Date.now()-started)/1000)+' 秒';},1000);
    const resp=files.length?await api('/api/import',{space:'personal',files}):{results:[]};
    results.push(...resp.results);
    const ok=results.some(x=>!x.error);
    if(ok){
      progress.textContent='正在更新简报…';
      if(session.space!=='personal')session.allowNotify=false;
      await load(resp.date,'personal',true);
    }
    const partial=results.some(r=>r.error||r.media?.failed||r.media?.skipped);
    const note=media&&partial?(browserMode?'<p class="quiet">部分附件未识别。请核对格式与识别选项，确认网络可加载模型，再分批重试。</p>':'<p class="quiet">部分文件或附件未识别。请核对识别选项、本机服务及文件限制，点击「继续导入」分批重试。</p>'):'';
    show(!ok?'文件未导入':partial?'导入完成，请检查结果':'导入完成',`<div role="status">${results.map(resultLine).join('')}${note}</div>`,false,btn('import','继续导入','plus')+(ok?btn('close','查看简报','arrow','','primary'):''));
  }finally{
    session.busy=false;
    clearInterval(ticker);
    if(form.isConnected){
      controls.forEach(el=>el.disabled=false);
      progress.hidden=true;
      if(needsDates){
        // Keep bytes only during a short confirmation, never in persistent storage.
        bufferTimer=setTimeout(clearImportBuffers,90000);
        renderDateChoices(pending);
        checkImport();
        const first=$('#date-choices select:invalid');
        first?.focus({preventScroll:true});
        first?.scrollIntoView({block:'center'});
      }else{
        clearImportBuffers();
        go.textContent='重新导入';
        go.focus({preventScroll:true});
      }
    }
  }
}

export function editImport(input){
  if(input.hasAttribute('data-group'))pending[Number(input.dataset.group)].group=input.value;
}

export function changeImport(input){
  if(input.id==='files'){addFiles([...input.files]);input.value='';}
  if(input.name==='consent'&&!input.checked)clearImportBuffers();
  if(input.name==='order'){renderDateChoices(pending);checkImport();}
  if(input.hasAttribute('data-order'))pending[Number(input.dataset.order)].order=input.value;
  if(['audio','image'].includes(input.name))mediaSettings(input).catch(error);
}

export function bindFileDrops(){
  for (const evt of ['dragover','drop','dragleave'])document.addEventListener(evt,e=>{
    if(!(e instanceof DragEvent)||!e.dataTransfer?.types?.includes('Files'))return;
    e.preventDefault();
    const area=$('#drop');if(!area||session.busy)return;
    area.classList.toggle('over',evt==='dragover');
    if(evt==='drop')addFiles([...e.dataTransfer.files]);
  });
}
