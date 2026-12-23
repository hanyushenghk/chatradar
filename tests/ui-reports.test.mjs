import test from 'node:test';
import assert from 'node:assert/strict';
import { esc } from '../web/format.js';
import {
  briefText, checkDigest, digestChanged, importantItems, sourceFor, staleSources
} from '../web/reports-model.js';
import {
  mediaSummary, messageOrigin, reportContext, searchMessages
} from '../web/messages-model.js';
import { sourcesChanged } from '../web/state.js';

const day='2026-12-22';
const group='示例群';
const messages=[
  {id:'old',group,sender:'Sam',text:'昨日',at:'2026-12-21T10:20'},
  {id:'a',group,sender:'Jo',text:'PRICE 20',at:day+'T08:00',media:'audio'},
  {id:'b',group,sender:'Bo',text:'补录的收据',at:day+'T08:01',mediaKinds:['image']},
  {id:'c',group,sender:'Jo',text:'排除词',at:day+'T08:02',source:'whatsapp'}
];
const byId=new Map(messages.map(message=>[message.id,message]));
const report={
  date:day,staleIds:['b'],
  important:[
    {id:'a', kinds:['需回复','商机','报价','未知类型']},
    {id:'b', kinds:['付款']},
    {id:'old', kinds:['截止日期']},
    {id:'gone', kinds:['付款']}
  ]
};
const snapshot={
  date:day,space:'personal',today:day,lastImport:day+'T11:22',
  prefs:{keywords:[],exclude:[],following:[],done:[]},
  brief:{
    ...report,count:3,tasks:[],
    topics:[{title:'样品',summary:'确认样品报价',ids:['a'],groups:[group]}],
    groups:[{name:group,count:3,summary:'采购'}]
  }
};

test('Archived priorities preserve order and reject stale, cross-day and missing content',()=>{
  const rows=importantItems(report,day,byId);
  assert.deepEqual(rows.map(row=>row.id),['a','b','old','gone']);
  assert.deepEqual(rows.map(row=>row.msg),[messages[1],null,null,null]);
  assert.deepEqual(rows.map(row=>row.stale),[false,true,false,false]);
  assert.deepEqual(rows[0].kinds,['商机','报价','需回复']);
  assert.deepEqual(importantItems({},day,byId),[]);
  const stale=staleSources(report);
  assert.equal(sourceFor('b',day,stale,byId).msg,null);
  assert.deepEqual(reportContext(messages,day,stale),[messages[1],messages[3]]);
});

test('A generated digest cites only visible topics on the selected day',()=>{
  const digest={mode:'extract',summary:'报价',ids:['a'],groups:1,total:1};
  assert.equal(checkDigest(digest,snapshot,byId),digest);
  for(const bad of [
    {ids:[]},{ids:['c']},{ids:['gone']},{total:0},{summary:' '},{groups:1.2},{mode:'unknown'}
  ])assert.throws(()=>checkDigest({...digest,...bad},snapshot,byId),/当日来源/);
  const yesterday={...snapshot,date:'2026-12-21'};
  assert.throws(()=>checkDigest(digest,yesterday,byId),/当日来源/);
});

test('Text export marks unavailable evidence and includes media verification prompts',()=>{
  const text=briefText(snapshot,byId);
  assert.match(text,/ChatRadar · 2026-12-22 · 我的空间/);
  assert.match(text,/【商机、报价、需回复】示例群 · Jo · 2026-12-22 08:00 · 语音转写，需核对\nPRICE 20/);
  assert.match(text,/原文已补充识别/);
  assert.doesNotMatch(text,/补录的收据|昨日|排除词/);
  assert.match(mediaSummary(['a','b'],byId),/语音转写、图片识别/);
  assert.equal(messageOrigin(messages[3]),' · WhatsApp Business');
  assert.equal(messageOrigin({source:'demo-whatsapp'}),' · 模拟收件');
});

test('Search matches original text, sender and group while honoring an optional day',()=>{
  assert.deepEqual(searchMessages(messages,' price '),[messages[1]]);
  assert.deepEqual(searchMessages(messages,'JO'),[messages[1],messages[3]]);
  assert.deepEqual(searchMessages(messages,'昨日',day),[]);
  assert.deepEqual(searchMessages(messages,'示例群',day),messages.slice(1));
  assert.equal(esc('<img src="x" onerror=alert(1)>'),'&lt;img src=&quot;x&quot; onerror=alert(1)&gt;');
});

test('Source changes invalidate digest results while a done toggle does not',()=>{
  assert.equal(sourcesChanged(undefined,snapshot),true);
  assert.equal(sourcesChanged(snapshot,{...snapshot,prefs:{...snapshot.prefs,done:['a']}}),false);
  for(const change of [
    {space:'demo'},{date:'2026-12-21'},{today:'2026-12-23'},
    {lastImport:day+'T12:00'}, {demoActive:true}, {brief:{...snapshot.brief,count:4}},
    ...['exclude','keywords','following'].map(k=>({prefs:{...snapshot.prefs,[k]:['a']}}))
  ])assert.equal(sourcesChanged(snapshot,{...snapshot,...change}),true);
});

test('Polling notices pending, failed, complete and supplemented reports',()=>{
  const original={reports:[report]};
  assert.equal(digestChanged(original,original),false);
  for(const change of [{digestPending:true},{digestError:'暂不可用'},{digest:{}},{staleIds:[]}]){
    assert.equal(digestChanged({reports:[{...report,...change}]},original),true);
  }
});
