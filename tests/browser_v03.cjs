// Run with node tests/browser_v03.cjs. Requires real local Whisper, macOS Vision and the synthetic example ZIP.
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
const chrome = process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

async function run(){
  const data = fs.mkdtempSync(path.join(os.tmpdir(), 'chatradar-qa-v03-'));
  const service = spawn('python3', ['-B','server.py','--port','0','--data-dir',data],
      {cwd,env:{PATH:process.env.PATH,HOME:data,TMPDIR:data,LANG:'en_US.UTF-8'},stdio:['ignore','pipe','inherit']});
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
    const p = await browser.newPage({viewport:{width:1440,height:1040}});
    p.setDefaultTimeout(8000);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    await p.route('**/*', route=>route.request().url().startsWith(origin)?route.continue():route.abort());
    const L=q=>p.locator(q);
    const click=q=>L(q).first().click();
    const shown=q=>L(q).first().waitFor();
    const nav=key=>click('.side [data-act="nav"][data-id="'+key+'"]');
    const close=()=>click('.modalfoot [data-act=close]');
    const endpoint=key=>p.waitForResponse(r=>r.url()===origin+'api/'+key,{timeout:210000});
    const sample=path.join(cwd,'examples','跨境采购群示例.zip');
    let imports=0;
    p.on('request',r=>{if(r.url()===origin+'api/import')imports++;});
    console.log('Chrome '+browser.version()+' / Node '+process.version);
    await p.goto(origin);
    async function uploadMedia(replay){
      await click('.top [data-act=import]');
      await L('#files').setInputFiles(sample);
      for(const kind of ['audio','image']){
        const choice=L('[name='+kind+']');
        assert(!await choice.isChecked());
        await choice.check();
      }
      await L('[name=consent]').check();
      const imported=endpoint('import');
      await click('#importgo');
      const {date,results:[item]}=await (await imported).json();
      assert.equal(date,'2026-12-22');
      assert.equal(item.error,'');
      assert.deepEqual([item.added,item.duplicates],replay?[0,7]:[7,0]);
      assert.deepEqual(item.media,{audio:replay?0:2,image:replay?0:3,reused:replay?5:0,failed:0,skipped:0});
      const receipt=await L('.importline').innerText();
      assert.match(receipt,replay?/已复用 5 个/:/语音转写 2 个 · 图片识别 3 个/);
      await close();
      assert.equal(await L('.stats b').nth(1).innerText(),'7');
    }
    await uploadMedia(false);
    await shown('.important .important-row');
    assert.equal(await L('.important .pill').innerText(),'6');
    const out=path.join(cwd,'.test-artifacts','v3');
    fs.mkdirSync(out,{recursive:true});
    await click('[data-act=important-more]');
    assert.equal(await L('button.important-row').count(),6);
    await p.evaluate(()=>window.scrollTo(0,0));
    await p.screenshot({path:path.join(out,'brief.png'),animations:'disabled'});
    for(const [category,evidence] of [['商机','39 美元'],['报价','$200'],['付款','128.50'],
                                      ['截止日期','2026/12/30'],['需回复','请回复报价']]){
      await click('[data-act=important-filter][data-id="'+category+'"]');
      const expand=L('[data-act=important-more]');
      if(await expand.count())await expand.click();
      const row=L('button.important-row').filter({hasText:evidence});
      assert.equal(await row.count(),1,category+' missing '+evidence);
      assert((await row.locator('.important-tag').allTextContents()).includes(category));
      await row.click();
      const source=await L('.focused').innerText();
      assert(source.includes(evidence));
      if(category!=='商机')assert.match(source,category==='报价'?/语音转写/:/图片识别/);
      await p.keyboard.press('Escape');
      await L('dialog[open]').waitFor({state:'hidden'});
    }
    console.log('AC-22 all five categories and source links OK');
    await uploadMedia(true);
    await nav('search');
    for(const [query,label] of [['2000美元','语音转写'],['HK-2048','图片识别']]){
      await L('#q').fill(query);
      const found=L('#matches .result');
      assert.equal(await found.count(),1);
      assert((await found.innerText()).includes(label));
      assert((await found.innerText()).includes(query));
    }
    console.log('AC-23/24 speech, receipt, order, screenshot, replay and search OK');
    await nav('brief');
    await click('.top [data-act=import]');
    await L('#files').setInputFiles({name:'dates.txt',mimeType:'text/plain',
      buffer:Buffer.from('26/07/15, 08:30 - Test: Confirm date')});
    await L('[name=consent]').check();
    await click('#importgo');
    const select=L('#date-choices select[data-order="0"]');
    await select.waitFor();
    assert.match(await select.innerText(),/2015-07-26/);
    assert.match(await select.innerText(),/2026-07-15/);
    assert(await select.evaluate(el=>el.required&&el.validity.valueMissing));
    await click('#importgo');
    assert.equal(imports,2);
    await select.selectOption('ymd');
    const submitted=endpoint('import');
    await click('#importgo');
    const {date,results:[record]}=await (await submitted).json();
    assert.equal(date,'2026-07-15');
    assert.equal(record.added,1);
    assert.equal(imports,3);
    await close();
    assert.equal(await L('.stats b').nth(1).innerText(),'1');
    assert.deepEqual(errors,[]);
    console.log('AC-25 ambiguous date blocked until explicit YMD selection OK');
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
