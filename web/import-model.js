export const audioExtensions=['wav','opus','ogg','m4a','mp3','aac'];
export const imageExtensions=['jpg','jpeg','png','webp','heic','heif','tiff','tif'];
export const dateOrders={mdy:'月 / 日 / 年',dmy:'日 / 月 / 年',ymd:'年 / 月 / 日',ydm:'年 / 日 / 月'};

export function attachmentType(file){
  const ext=file.name.toLowerCase().split('.').pop();
  return audioExtensions.includes(ext)?'audio':imageExtensions.includes(ext)?'image':'';
}
export const audioLanguages={auto:'自动识别',zh:'中文',en:'英语',es:'西班牙语',pt:'葡萄牙语',fr:'法语',de:'德语',ja:'日语',ko:'韩语',ar:'阿拉伯语',hi:'印地语',ru:'俄语',it:'意大利语'};

// Validate the entire batch before matching a single preview to a file.
export function dateChoices(results,count){
  const invalid=()=>Error('日期预检结果不完整，请重试，或手动设置日期顺序。');
  if(!Array.isArray(results)||results.length!==count)throw invalid();
  return results.map(row=>{
    if(row?.ambiguous===false)return [];
    if(row?.ambiguous!==true||!Array.isArray(row.options))throw invalid();
    const options=row.options.filter(o=>typeof o?.value==='string'&&Object.hasOwn(dateOrders,o.value)&&typeof o.example==='string'&&o.example.trim());
    if(new Set(options.map(o=>o.value)).size<2)throw invalid();
    return options;
  });
}

export function needsConfirmation(items){
  return items.some(item=>item.choices?.length&&!item.choices.some(o=>o.value===item.order));
}

export function importStatus(items,{audio,image}){
  const types=new Set(items.map(item=>attachmentType(item.file)));
  const missing=[];
  if(types.has('audio')&&!audio)missing.push('语音转文字');
  if(types.has('image')&&!image)missing.push('图片识别');
  const invalid=items.length>20||items.reduce((sum,item)=>sum+item.file.size,0)>34*1024*1024;
  return {invalid,missing,disabled:!items.length||invalid||missing.length>0};
}

export function importFiles(items,order,options){
  return items.map(item=>({
    name:item.file.name,
    data:item.data,
    group:item.group.trim()||(attachmentType(item.file)?'附件导入':''),
    order:order==='auto'&&item.choices?.length?item.order:order,
    ...options
  }));
}
