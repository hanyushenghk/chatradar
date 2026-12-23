const hasMedia=(m,kind)=>m?.media===kind||m?.mediaKinds?.includes(kind);

function mediaLabel(audio,image){
  if(image)return (audio?'语音转写、':'')+'图片识别，请对照原图核对金额';
  return audio?'语音转写，需核对':'';
}

export function mediaSummary(ids,messageById){
  return mediaLabel(ids.some(id=>hasMedia(messageById.get(id),'audio')),ids.some(id=>hasMedia(messageById.get(id),'image')));
}

export function messageOrigin(m){
  if(!m)return '';
  const label=mediaLabel(hasMedia(m,'audio'),hasMedia(m,'image'));
  if(label)return ' · '+label;
  if(m.source==='demo-whatsapp')return ' · 模拟收件';
  if(m.source==='whatsapp')return ' · WhatsApp Business';
  return '';
}

export function searchMessages(messages,query,day=''){
  const needle=query.trim().toLocaleLowerCase();
  return messages.filter(m=>
    (!day||m.at.startsWith(day)) &&
    (!needle||[m.sender,m.text,m.group].some(x=>x.toLocaleLowerCase().includes(needle))));
}

export function reportContext(messages, day, staleIds){
  return messages.filter(m=>m.at.slice(0,10)===day&&!staleIds.has(m.id));
}
