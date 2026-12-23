// Run with node tests/browser.cjs. Uses only a fresh data directory and an ephemeral port.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {spawn} = require('node:child_process');
const {once} = require('node:events');
const os = require('node:os');
const path = require('node:path');
const {chromium} = require(require.resolve('playwright', {paths: [__dirname,
  path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const cwd = path.join(__dirname, '..');
const files = ['出海交流群.txt', '设计交流.txt'].map(f=>path.join(cwd, 'examples', f));
const chrome = process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

async function run(){
  const data = fs.mkdtempSync(path.join(os.tmpdir(), 'chatradar-e2e-'));
  const service = spawn('python3', ['-B','server.py','--port','0','--data-dir',data],
      {cwd,env:{...process.env, CHATRADAR_MODEL:''},stdio:['ignore','pipe','inherit']});
  let browser;
  try {
    const origin = await new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>reject(Error('Test server startup timed out')),8000);
      service.once('error',reject);
      service.once('exit',()=>{clearTimeout(timeout);reject(Error('Test server stopped'))});
      service.stdout.once('data',chunk=>{
        clearTimeout(timeout);
        const url=chunk.toString().match(/http:\/\/127\.0\.0\.1:\d+\//)?.[0];
        if (!url || url.includes(':8765/')) reject(Error('Unexpected test port'));
        else resolve(url);
      });
    });
    browser = await chromium.launch({headless:true,executablePath:fs.existsSync(chrome)?chrome:undefined});
    const p = await browser.newPage({viewport:{width:1350,height:890}});
    p.setDefaultTimeout(4500);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    await p.route('**/*', route=>route.request().url().startsWith(origin)?route.continue():route.abort());
    const L=q=>p.locator(q);
    const click=q=>L(q).first().click();
    const shown=q=>L(q).first().waitFor();
    const nav=key=>click('.side [data-act="nav"][data-id="'+key+'"]');
    async function upload(repeat){
      await click('.top [data-act="import"]');
      await L('#files').setInputFiles(files);
      assert.equal(await L('.uploadrow').count(),2);
      await L('[name="consent"]').check();
      await click('#importgo');
      await shown('.importline');
      const lines=await L('.importline').allTextContents();
      assert.equal(lines.length,2);
      for (const line of lines) assert.match(line,repeat?/新增 0 条 · 重复 4 条/:/新增 4 条 · 重复 0 条/);
      await click('.modalfoot [data-act="close"]');
      await shown('.hero');
      assert.deepEqual(await L('.stats b').allTextContents(),['2','6','1']);
    }
    await p.goto(origin);
    await shown('.hero');
    assert.match(await L('.workspace').innerText(),/演示空间/);
    await upload(false);
    await upload(true);
    console.log('AC-01/02 import + replay OK');
    await click('.topic .star');
    await shown('.topic .star.on');
    await p.reload();await shown('.topic .star.on');
    await click('.topic h3 button');
    await shown('.evidence .result');
    assert.equal(await L('.evidence .result').count(),5);
    await click('.evidence .result');
    await shown('.focused');
    assert.match(await L('.focused').innerText(),/Shopify/);
    await click('[data-act="return-topic"]');
    await click('dialog [data-act="history"]');
    assert.equal(await L('.timeline>div').count(),2);
    await p.keyboard.press('Escape');
    assert.equal(await L('dialog[open]').count(),0);
    await nav('tasks');
    await click('.tasks .tick');
    await shown('.tasks .completed');
    await p.reload();await shown('.hero');
    await nav('tasks');await shown('.tasks .completed');
    await nav('search');await L('#q').fill('报价');
    assert.equal(await L('#matches .result').count(),1);
    await click('.workspace');
    await click('[data-act="switch"][data-id="demo"]');
    await p.getByText('AI 视频工具出现批量字幕需求',{exact:true}).first().waitFor();
    assert.equal(await L('.star.on').count(),0);
    assert.deepEqual(await L('.stats b').allTextContents(),['6','41','3']);
    await nav('reports');await shown('.narrow .block h4');
    await click('.workspace');
    await click('[data-act="switch"][data-id="personal"]');
    await shown('.topic .star.on');
    await nav('settings');await click('[data-act="clear"]');await click('[data-act="confirm-clear"]');
    await shown('.empty');
    await p.reload();await shown('.empty');
    assert.equal(await L('.topic').count(),0);
    console.log('AC-03/04/05/06/07 grouping + source + timeline + task + search + isolation + report + clear OK');
    await p.setViewportSize({width:390,height:844});
    await click('.top [data-act="menu"]');
    await click('.workspace');
    await click('[data-act="switch"][data-id="demo"]');
    await shown('.topic');
    await click('.topic h3 button');await shown('.drawer .result');
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await p.keyboard.press('Escape');
    assert.deepEqual(errors,[]);
    console.log('AC-08 mobile + Escape OK');
  } finally {
    if (browser) await browser.close();
    if (service.exitCode===null && !service.signalCode){
      const stop=once(service,'exit');
      service.kill('SIGTERM');await stop;
    }
    fs.rmSync(data,{recursive:true,force:true});
  }
}
run().catch(e=>{console.error(e);process.exitCode=1;});
