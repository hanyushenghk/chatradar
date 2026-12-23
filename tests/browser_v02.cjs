// Run with node tests/browser_v02.cjs. Uses only a fresh data directory and an ephemeral port.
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
  const data = fs.mkdtempSync(path.join(os.tmpdir(), 'chatradar-e2e-'));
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
    const p = await browser.newPage({viewport:{width:1350,height:890}});
    p.setDefaultTimeout(4500);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.message));
    await p.route('**/*', route=>route.request().url().startsWith(origin)?route.continue():route.abort());
    const L=q=>p.locator(q);
    const click=q=>L(q).first().click();
    const shown=q=>L(q).first().waitFor();
    const nav=key=>click('.side [data-act="nav"][data-id="'+key+'"]');
    const payment39='我们也在找图片翻译插件，如果能保留字体，每月愿意付 39 美元。';
    const payment29='有团队愿意每月付 29 美元，前提是能一次处理整个文件夹。';
    function paymentCitation(summary, amount, quote){
      // Reject a second, unqualified amount even if a correct quote appears later.
      assert.equal(summary.split(amount+' 美元').length,2);
      const cited=[...summary.matchAll(/付费条件原文〔(\d+)〕 「([^」]+)」/gu)]
        .find(match=>match[2]===quote);
      assert.ok(cited,amount+' 美元的完整付费条件与来源编号缺失');
      return Number(cited[1]);
    }
    async function verifyPaymentSource(number, quote){
      const source=L('.digest-sources .result').nth(number-1);
      assert.equal(await source.locator('.source-number').textContent(),String(number));
      assert((await source.locator('p').innerText()).includes(quote));
    }
    const narrow = {width:320,height:640};
    const fits = async selector => {
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow');
      if(selector) assert(await L(selector).evaluate(el=>el.scrollWidth<=el.clientWidth),'overflow in '+selector);
    };
    const escape = async () => {
      await p.keyboard.press('Escape');
      await L('dialog[open]').waitFor({state:'hidden'});
    };
    const receive = async message => {
      await click('[data-act="demo-event"][data-id="receive"]');
      await L('.brief-notice').getByText(message).waitFor();
      assert.equal(await L('.stats b').nth(1).textContent(),'44');
    };
    console.log('Chrome '+browser.version()+' / Node '+process.version);
    await p.goto(origin);
    await shown('.hero');
    assert.deepEqual(await L('.stats b').allTextContents(),['6','41','3']);
    await click('.progresslink');
    await p.waitForURL(origin+'progress.html');
    assert.match(await L('body').innerText(),/开发进度/);
    assert.match(await L('body').innerText(),/个人 WhatsApp/);
    await p.setViewportSize(narrow);
    await fits();
    await p.goto(origin);
    await shown('.hero');
    await fits();
    console.log('AC-15 progress, 320px home OK');
    await receive(/新增 3 条 · 重复 0 条 · 忽略 1 条/);
    await click('.brief-status-actions [data-act="topic"]');
    await shown('.evidence .result');
    const evidence=await L('dialog[open]').innerText();
    assert.match(evidence,/多语言商品图批量翻译需求/);
    assert.match(evidence,/39 美元/);
    assert(evidence.includes(payment39));
    assert.match(evidence,/独立站卖家交流/);
    assert.match(evidence,/跨境工具工坊/);
    assert.doesNotMatch(evidence,/虚构私聊/);
    const evidenceIds=await L('.evidence .result').evaluateAll(nodes=>nodes.map(n=>n.dataset.id));
    assert.equal(evidenceIds.length,3);
    await fits('dialog[open]');
    await escape();
    await receive(/新增 0 条 · 重复 3 条 · 忽略 1 条/);
    console.log('AC-12/13 simulated receipt, replay, two groups and evidence OK');
    const response=p.waitForResponse(r=>r.url()===origin+'api/digest',{timeout:150000});
    await click('[data-act="digest"]');
    const d=await (await response).json();
    assert.equal(d.mode,'model',d.reason);
    assert.match(d.provider,/Qwen/i);
    assert.equal(d.total,44);
    assert.equal(d.ids.length,12);
    assert.deepEqual(d.ids.slice(0,3).sort(),evidenceIds.sort());
    assert.match(d.summary,/〔1–3〕/);
    await shown('#digest .digest-result');
    assert.match(await L('#digest .badge').innerText(),/本机 AI .*Qwen/i);
    assert.equal(await L('#digest .digest-content').textContent(),d.summary);
    const homeSummary=await L('#digest .digest-content').innerText();
    const ref39=paymentCitation(homeSummary,39,payment39);
    const ref29=paymentCitation(homeSummary,29,payment29);
    assert.match(await L('#digest footer').innerText(),/取样 12 \/ 44 条可用消息/);
    await fits('#digest');
    await click('[data-act="digest-source"]');
    await shown('.digest-sources .result');
    assert.deepEqual(await L('.digest-sources .source-number').allTextContents(),d.ids.map((_,i)=>String(i+1)));
    assert.deepEqual(await L('.digest-sources .result').evaluateAll(nodes=>nodes.map(n=>n.dataset.id)),d.ids);
    await verifyPaymentSource(ref39,payment39);
    await verifyPaymentSource(ref29,payment29);
    await fits('dialog[open]');
    await click('.digest-sources .result');
    await shown('.focused');
    assert.match(await L('.focused').innerText(),/多语言商品图批量翻译需求/);
    await escape();
    console.log('AC-14 '+d.provider+' manual digest and 12 numbered sources OK');
    await click('[data-act="demo-event"][data-id="reset"]');
    await L('.brief-notice').waitFor({state:'hidden'});
    assert.deepEqual(await L('.stats b').allTextContents(),['6','41','3']);
    assert.equal(await L('.digest-result').count(),0);
    assert.equal(await p.getByText(/多语言商品图批量翻译需求/).count(),0);
    console.log('AC-13/15 reset and Escape OK');

    await p.setViewportSize({width:1350,height:890});
    // Generate yesterday's authorized synthetic personal-space data in memory.
    const day=new Date();
    day.setDate(day.getDate()-1);
    const ds=[day.getFullYear(),day.getMonth()+1,day.getDate()].join('/');
    const files=['我们每周要给 200 张商品图翻译文字，想批量保留原来的排版。','我们也在找图片翻译插件，如果能保留字体，每月愿意付 39 美元。']
      .map((text,i)=>({name:'QA-'+i+'.txt',mimeType:'text/plain',
        buffer:Buffer.from('['+ds+', 09:1'+i+':00] Test'+i+': [多语言商品图批量翻译需求] '+text)}));
    await click('.top [data-act="import"]');
    await L('#files').setInputFiles(files);
    await L('[name=consent]').check();
    await click('#importgo');
    await shown('.importline');
    const lines=await L('.importline').allTextContents();
    assert.equal(lines.length,2);
    for(const line of lines) assert.match(line,/新增 1 条 · 重复 0 条/);
    await click('.modalfoot [data-act=close]');
    await shown('.hero');
    assert.equal(await L('.stats b').nth(1).textContent(),'2');
    assert.equal(await L('[data-act=demo-event]').count(),0);
    await nav('settings');
    assert.match(await L('.intake-settings').innerText(),/未配置/);
    assert.equal(await L('[name=receive]').count(),0);
    console.log('AC-11/15 synthetic personal import, isolation, intake disabled OK');
    const auto=L('[name=autoDigest]'),schedule=L('[name=schedule]'),consent=L('[name=autoDigestConsent]');
    assert(!(await auto.isChecked()));
    assert(await auto.isDisabled());
    await schedule.check();
    await L('[name=time]').fill('00:00');
    await auto.check();
    assert(await consent.evaluate(e=>e.required&&!e.validity.valid));
    assert.match(await L('#auto-digest-ok').innerText(),/在本机自动处理群消息并随日报保存摘要/);
    await consent.check();
    const saved=p.waitForResponse(r=>r.url()===origin+'api/prefs');
    await click('#settings [type=submit]');
    assert((await saved).ok());
    await L('#auto-digest-ok').waitFor({state:'hidden'});
    assert(await auto.isChecked());
    await nav('reports');
    await L('.report-digest').first().waitFor({timeout:90000});
    assert.equal(await L('.report-digest').count(),1);
    assert.match(await L('.report-digest .badge').innerText(),/本机 AI .*Qwen/i);
    const reportRef39=paymentCitation(await L('.report-digest .digest-content').innerText(),39,payment39);
    assert.match(await L('.report-digest footer').innerText(),/覆盖 2 个群 · 取样 2 \/ 2 条/);
    await click('[data-act=report-source]');
    await shown('.digest-sources .result');
    assert.deepEqual(await L('.digest-sources .source-number').allTextContents(),['1','2']);
    assert.match(await L('.digest-sources').innerText(),/39 美元/);
    await verifyPaymentSource(reportRef39,payment39);
    await escape();
    await nav('settings');
    await schedule.uncheck();
    assert(await auto.isDisabled());
    assert(!(await auto.isChecked()));
    await click('[data-act=clear]');
    await click('[data-act=confirm-clear]');
    await shown('.empty');
    await p.reload();
    await shown('.empty');
    await nav('settings');
    assert(!(await schedule.isChecked()));
    assert(!(await auto.isChecked()));
    await nav('reports');
    await shown('.empty');
    assert.equal(await L('.report-digest').count(),0);
    assert.deepEqual(errors,[]);
    console.log('AC-16 consent, automatic local Qwen report, sources and clear OK');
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
