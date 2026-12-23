import test from 'node:test';
import assert from 'node:assert/strict';
import {
  attachmentType, dateChoices, importFiles, importStatus, needsConfirmation
} from '../web/import-model.js';

const file = (name, size=10) => ({file:{name,size}, group:'', data:'eA=='});
const options = [
  {value:'mdy',example:'2026-03-04'},
  {value:'dmy',example:'2026-04-03'}
];

test('A mixed batch requires each standalone media recognizer separately',()=>{
  const items=['chat.txt','a.OPUS','b.HEiC','images.ZIP'].map(name=>file(name));
  assert.deepEqual(items.map(item=>attachmentType(item.file)),['','audio','image','']);
  assert.deepEqual(importStatus(items,{}).missing,['语音转文字','图片识别']);
  assert.deepEqual(importStatus(items,{audio:true}).missing,['图片识别']);
  assert.equal(importStatus(items,{audio:true,image:true}).disabled,false);
  assert.equal(importStatus([items[3]],{}).disabled,false);
});

test('Empty, too many and over-budget batches are disabled',()=>{
  const batch=Array.from({length:20},()=>file('chat.txt',0));
  assert.equal(importStatus([],{}).disabled,true);
  assert.equal(importStatus(batch,{}).disabled,false);
  assert.equal(importStatus([...batch,file('extra.txt')],{}).invalid,true);
  const five=Array.from({length:5},()=>file('chat.zip',7*1024*1024));
  five[0].file.size-=1024*1024;
  assert.equal(importStatus(five,{}).disabled,false);
  five[0].file.size++;
  assert.equal(importStatus(five,{}).disabled,true);
});

test('Ambiguous dates stay blocked until an available interpretation is chosen for each file',()=>{
  const choices=dateChoices([{ambiguous:true,options},{ambiguous:false},{ambiguous:true,options}],3);
  const items=choices.map((choices,i)=>({...file(i+'.txt'),choices}));
  assert.equal(needsConfirmation(items),true);
  items[0].order='dmy';
  items[2].order='ymd';
  assert.equal(needsConfirmation(items),true);
  items[2].order='mdy';
  assert.equal(needsConfirmation(items),false);
  assert.deepEqual(importFiles(items,'auto',{}).map(f=>f.order),['dmy','auto','mdy']);
  assert.deepEqual(importFiles(items,'ydm',{}).map(f=>f.order),['ydm','ydm','ydm']);
});

test('A partial or malformed preview cannot unlock import',()=>{
  for(const bad of [null,[],[{ambiguous:true}], [{ambiguous:'false'}],
    [{ambiguous:true,options:[options[0],options[0]]}],
    [{ambiguous:true,options:[options[0],{value:'constructor',example:'bad'}]}],
    [{ambiguous:true,options:[options[0],{value:'dmy',example:'   '}]}]
  ])assert.throws(()=>dateChoices(bad,1),/日期预检结果不完整/);
  assert.throws(()=>dateChoices([{ambiguous:false}],2),/日期预检结果不完整/);
});

test('Media metadata and group defaults keep the import API shape',()=>{
  const items=[file('chat.zip'),file('a.png'),{...file('b.wav'),group:'  外贸群 '}];
  const media={audio:true,language:'es',image:true,mediaDate:'2026-12-22'};
  assert.deepEqual(importFiles(items,'auto',media),[
    {name:'chat.zip',group:'',order:'auto',data:'eA==',...media},
    {name:'a.png',group:'附件导入',order:'auto',data:'eA==',...media},
    {name:'b.wav',group:'外贸群',order:'auto',data:'eA==',...media},
  ]);
  assert.equal(items[1].group,'');
});
