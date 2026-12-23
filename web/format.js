export const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const fmt=(d,year=false)=>{let [y,m,n]=d.split('-');return (year?y+'年':'')+(+m)+'月'+(+n)+'日'};
export const weekday=d=>'周'+'日一二三四五六'[new Date(d+'T12:00:00').getDay()];
export const stamp=s=>s?String(s).slice(0,16).replace('T',' '):'尚未导入';
export const num=n=>n.toLocaleString('zh-CN');
