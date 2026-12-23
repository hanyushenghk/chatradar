// AC-27/30. Real local server, fresh workspace, two fictional exports, no model calls.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const os = require('node:os');
const path = require('node:path');
const {chromium} = require(require.resolve('playwright', {paths:[__dirname,
  path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const cwd = path.join(__dirname,'..');
const chrome = process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

const chats = [
  {name:'first.txt',group:'采购组',order:'dmy',date:'2026-04-03',text:'请回复报价 A27'},
  {name:'second.txt',group:'设计组',order:'mdy',date:'2026-03-04',text:'请回复报价 B30'}
];

async function verify(browser,origin) {
  const page = await browser.newPage({viewport:{width:320,height:700}});
  page.setDefaultTimeout(8000);
  const L = selector=>page.locator(selector);
  const errors = [], posts = [];
  page.on('pageerror',error=>errors.push(error.message));
  page.on('console',msg=>{ if (msg.type()==='error') errors.push(msg.text()); });
  page.on('requestfailed',r=>errors.push(r.url()+' '+r.failure()?.errorText));
  page.on('response',r=>{ if (r.status()>=400) errors.push(r.url()+' '+r.status()); });
  await page.route('**/*',route=>{
    const request = route.request();
    if (!request.url().startsWith(origin)) {
      errors.push('External request '+request.url());
      return route.abort();
    }
    if (request.method()==='POST') posts.push(request);
    return route.continue();
  });
  const postPaths = ()=>posts.map(request=>new URL(request.url()).pathname);
  async function checkWidth() {
    assert(await page.evaluate(()=>innerWidth===320 && document.documentElement.scrollWidth<=innerWidth &&
      [...document.querySelectorAll('dialog[open],dialog[open] .modalbody')].every(el=>el.scrollWidth<=el.clientWidth)),
    'Horizontal overflow at 320px');
  }
  await page.goto(origin);
  await L('.top [data-act=import]').click();
  await L('#files').setInputFiles(chats.map(({name,text})=>({
    name,mimeType:'text/plain',buffer:Buffer.from('03/04/2026, 09:30 - Test: '+text)
  })));
  for (const chat of chats) await page.getByLabel(chat.name+' 群名').fill(chat.group);
  const consent = L('[name=consent]'), submit = L('#importgo');
  assert(!await consent.isChecked());
  await submit.click();
  assert(await consent.evaluate(el=>el.validity.valueMissing && document.activeElement===el));
  assert.deepEqual(postPaths(),[],'No file bytes may be submitted without consent');

  await consent.check();
  await submit.click();
  await L('#date-choices').waitFor();
  await checkWidth();
  assert.deepEqual(postPaths(),['/api/preview']);
  assert.deepEqual(posts[0].postDataJSON().files.map(f=>f.name),chats.map(c=>c.name));
  const orders = L('#date-choices select');
  assert.equal(await orders.count(),2);
  for (const [i,chat] of chats.entries()) {
    const select = orders.nth(i);
    assert(await select.evaluate(el=>el.required && el.validity.valueMissing));
    assert((await select.locator('option[value="'+chat.order+'"]').innerText()).includes(chat.date));
  }
  await orders.nth(0).selectOption(chats[0].order);
  await submit.click();
  assert(await orders.nth(1).evaluate(el=>el.validity.valueMissing && document.activeElement===el));
  assert.deepEqual(postPaths(),['/api/preview'],'Neither file can be committed while a date is unresolved');
  await orders.nth(1).selectOption(chats[1].order);
  await submit.click();
  await L('.importline').first().waitFor();
  assert.deepEqual(postPaths(),['/api/preview','/api/import']);
  assert.deepEqual(posts[1].postDataJSON().files.map(({name,group,order})=>({name,group,order})),
    chats.map(({name,group,order})=>({name,group,order})));
  const receipts = await L('.importline').allTextContents();
  assert.equal(receipts.length,2);
  for (const line of receipts) assert.match(line,/新增 1 条 · 重复 0 条/);
  await L('.modalfoot [data-act=close]').click();
  console.log('AC-27 PASS · no POST before consent, one preview, no partial commit, one import with DMY + MDY');

  await page.reload();
  await L('.top [data-act=menu]').click();
  await L('.side [data-act=nav][data-id=search]').click();
  await L('#matches .result').first().waitFor();
  assert.equal(await L('#matches .result').count(),2);
  for (const {group,date,text} of chats) {
    await L('#q').fill(group);
    const result = L('#matches .result');
    assert.equal(await result.count(),1);
    assert.equal(await result.locator('time').innerText(),date+' 09:30');
    await result.click();
    assert.equal(await L('dialog .widgettitle h3').innerText(),group);
    assert.equal(await L('.focused p').innerText(),text);
    await checkWidth();
    await page.keyboard.press('Escape');
    await L('dialog[open]').waitFor({state:'hidden'});
    assert(await result.evaluate(el=>document.activeElement===el));
  }
  assert.deepEqual(postPaths(),['/api/preview','/api/import']);
  assert.deepEqual(errors,[]);
  console.log('AC-30 PASS · 320px, reload, two dates/groups, source search, Escape and focus return, no external requests or errors');
}

async function run() {
  const data = fs.mkdtempSync(path.join(os.tmpdir(),'chatradar-e2e-v04-'));
  const service = spawn('python3',['-B','server.py','--port','0','--data-dir',data],
    {cwd,env:{PATH:process.env.PATH,HOME:data,TMPDIR:data,LANG:'en_US.UTF-8'},stdio:['ignore','pipe','inherit']});
  let browser;
  try {
    const origin = await new Promise((resolve,reject)=>{
      const timeout = setTimeout(()=>reject(Error('Test service timed out')),8000);
      service.once('error',reject);
      service.once('exit',()=>{clearTimeout(timeout);reject(Error('Test service exited'));});
      service.stdout.once('data',chunk=>{
        clearTimeout(timeout);
        const url = chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+\//)?.[0];
        if (!url || url.includes(':8765/')) return reject(Error('Unexpected test URL'));
        resolve(url);
      });
    });
    browser = await chromium.launch({headless:true,executablePath:fs.existsSync(chrome)?chrome:undefined});
    console.log('Chrome '+browser.version()+' / Node '+process.version);
    await verify(browser,origin);
  } finally {
    if (browser) await browser.close();
    if (service.exitCode===null && !service.signalCode && service.pid) {
      const stop = once(service,'exit');
      service.kill('SIGTERM');
      await stop;
    }
    fs.rmSync(data,{recursive:true,force:true});
  }
}
run().catch(error=>{console.error(error);process.exitCode=1;});
