import { dateChoices, dateOrders, needsConfirmation } from './import-model.js';
import { api } from './api.js';
import { $ } from './components.js';
import { esc } from './format.js';

export function renderDateChoices(pending){
  const choices=$('#date-choices'),automatic=$('#importform').elements.order.value==='auto';
  const rows=automatic?pending.map((item,i)=>{
    if(!item.choices?.length)return '';
    return `<label class="field">${i+1}. ${esc(item.file.name)}
      <select required data-order="${i}" aria-describedby="date-check-info">
        <option value="">请选择日期顺序</option>
        ${item.choices.map(({value,example})=>`<option value="${value}" ${item.order===value?'selected':''}>${dateOrders[value]} · ${esc(example)}</option>`).join('')}
      </select></label>`;
  }).join(''):'';
  choices.hidden=!rows;
  choices.innerHTML=rows?`<h3 id="date-check-title">请确认聊天日期</h3>
    <small id="date-check-info">以下文件有多种日期读法。请对照聊天记录逐份选择正确的日期示例，再继续导入。</small>${rows}`:'';
}

export async function previewDates(items){
  const check=items.filter(item=>/\.(txt|zip)$/i.test(item.file.name)&&!item.choices);
  if(check.length){
    const files=check.map(item=>({name:item.file.name,data:item.data}));
    let response;
    try{response=await api('/api/preview',{space:'personal',files});}
    catch(e){throw Error('日期预检失败。'+e.message+' 请重试或手动指定日期顺序。');}
    const choices=dateChoices(response?.results,check.length);
    check.forEach((item,i)=>item.choices=choices[i]);
  }
  return needsConfirmation(items);
}
