// Run after npm run build. CHATRADAR_WEB_URL may name the verified public deployment.
// Uses a fresh browser profile, bundled synthetic fixtures and read-only HTTP.
'use strict';
const assert=require('node:assert/strict'),http=require('node:http'),fs=require('node:fs');
const path=require('node:path'),os=require('node:os');
const {once}=require('node:events');
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,
  path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const basedir=path.join(__dirname,'..','dist');
const headers=require('../vercel.json').headers[0].headers;
const mime={'.js':'text/javascript','.mjs':'text/javascript','.html':'text/html','.css':'text/css',
  '.svg':'image/svg+xml','.json':'application/json','.wasm':'application/wasm','.zip':'application/zip'};
function serve(req,res){
  const name=decodeURIComponent(new URL(req.url,'http://localhost').pathname);
  const file=path.resolve(basedir,'.'+(name==='/'?'/index.html':name));
  if(!file.startsWith(basedir+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){
    res.writeHead(404).end();return;
  }
  for(const {key,value} of headers)res.setHeader(key,value);
  res.setHeader('Content-Type',mime[path.extname(file)]||'application/octet-stream');
  res.setHeader('Content-Length',fs.statSync(file).size);
  fs.createReadStream(file).pipe(res);
}
async function run(){
  let browser,server,origin=process.env.CHATRADAR_WEB_URL;
  const failures=[];
  try{
    if(!origin){
      server=http.createServer(serve).listen(0,'127.0.0.1');
      await once(server,'listening');
      origin='http://127.0.0.1:'+server.address().port;
    }
    origin=new URL(origin).origin;
    browser=await chromium.launch({headless:true,executablePath:fs.existsSync(chrome)?chrome:undefined});
    async function fresh(){
      const context=await browser.newContext({viewport:{width:1350,height:885},serviceWorkers:'block'});
      await context.route('**/*',r=>{
        const req=r.request(), url=new URL(req.url());
        if(req.method()!=='GET'||url.origin!==origin||url.pathname.startsWith('/api/')||url.search){
          failures.push(req.method()+' unexpected request '+url.pathname);return r.abort();
        }
        return r.continue();
      });
      const p=await context.newPage();
      p.setDefaultTimeout(20000);
      p.on('pageerror',err=>failures.push(err.message));
      p.on('console',msg=>{if(msg.type()==='error')console.warn(msg.text().slice(0,220));});
      const r=await p.goto(origin);
      assert.equal(r.status(),200);
      assert.match(r.headers()['content-security-policy']||'',/connect-src 'self'/);
      await p.locator('.hero,[data-act="retry"]').first().waitFor({timeout:65000});
      assert(await p.locator('.hero').count(),(await p.locator('body').innerText()).slice(0,140));
      return p;
    }
    const p=await fresh();
    const L=q=>p.locator(q),click=q=>L(q).first().click();
    const nav=id=>click('.side [data-act=nav][data-id="'+id+'"]');
    assert.deepEqual(await L('.stats b').allTextContents(),['6','41','3']);
    await click('[data-act=digest]');
    await L('#digest').getByText('本地规则摘录',{exact:true}).waitFor();
    for(const repeat of [false,true]){
      await click('.top [data-act=import]');
      await L('#files').setInputFiles(['出海交流群.txt','设计交流.txt'].map(f=>path.resolve(__dirname,'../examples',f)));
      await L('[name=consent]').check();
      await click('#importgo');
      await L('.importline').first().waitFor();
      const lines=await L('.importline').allTextContents();
      assert.equal(lines.length,2);
      for(const line of lines)assert.match(line,repeat?/新增 0 条 · 重复 4 条/:/新增 4 条 · 重复 0 条/);
      await click('.modalfoot [data-act=close]');
      assert.deepEqual(await L('.stats b').allTextContents(),['2','6','1']);
    }
    await click('.topic .star');await L('.topic .star.on').first().waitFor();
    await p.reload();await L('.topic .star.on').first().waitFor();
    await nav('search');await L('#q').fill('报价');
    assert.equal(await L('#matches .result').count(),1);
    await click('#matches .result');await L('.focused').waitFor();await p.keyboard.press('Escape');
    const p2=await fresh();
    await p2.locator('.workspace').click();
    await p2.locator('[data-act=switch][data-id=personal]').click();
    await p2.getByText('导入第一份群聊记录').waitFor();
    await p2.setViewportSize({width:320,height:700});
    assert(await p2.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    console.log('AC-31/32 OK',origin,'digest, TXT, replay, search, reload, two independent profiles and mobile');
    await nav('settings');
    assert.equal(await L('[name=watch],[name=receive]').count(),0);
    await click('[data-act=clear]');await click('[data-act=confirm-clear]');
    await p.getByText('导入第一份群聊记录').waitFor();
    await p.reload();await p.getByText('导入第一份群聊记录').waitFor();
    if(process.env.CHATRADAR_WEB_MEDIA==='1'){
      for(const replay of [false,true]){
        await click('.top [data-act=import]');
        await L('#files').setInputFiles(path.resolve(__dirname,'../examples/跨境采购群示例.zip'));
        for(const name of ['audio','image','consent'])await L('[name='+name+']').check();
        await click('#importgo');
        await L('.importline').first().waitFor({timeout:270000});
        const receipt=await L('.importline').innerText();
        console.log('AC-31 ZIP',receipt);
        assert.match(receipt,replay?/已复用 5 个/:/语音转写 2 个 · 图片识别 3 个/);
        await click('.modalfoot [data-act=close]');
        assert.equal(await L('.stats b').nth(1).innerText(),'7');
      }
    }
    assert.deepEqual(failures,[]);
    console.log('AC-32 OK clear, same-origin GETs only, no API uploads');
  } finally{
    if(browser)await browser.close();
    if(server)server.close();
  }
}
run().catch(err=>{console.error(err);process.exitCode=1;});
