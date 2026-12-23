// Run with node tests/corpus_browser.cjs. Uses only a fresh data directory and an ephemeral port.
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {spawn, execFileSync} = require('node:child_process');
const {once} = require('node:events');
const os = require('node:os');
const path = require('node:path');
const {chromium} = require(require.resolve('playwright', {paths: [__dirname,
  path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const cwd = path.join(__dirname, '..');
const chrome = process.env.CHROME_BIN || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const {createHash}=require('node:crypto');
const lab=path.join(cwd,'.test-artifacts','wa-lab');
const input=path.join(lab,'sources','whatstk.zip');
const sha256=b=>createHash('sha256').update(b).digest('hex');
const started=performance.now();
const seconds=start=>Number(((performance.now()-start)/1000).toFixed(4));
const report={ac:'AC-19',command:'node tests/corpus_browser.cjs',scope:'local browser / public whatstk TXT examples',
  node:process.version,playwright:require(require.resolve('playwright/package.json',{paths:[__dirname,
    path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]})).version,
  source:'sources/whatstk.zip',stages:{},passed:false};
function baseline(){
  return execFileSync('python3',['-B','tests/product_baseline.py'],{cwd,encoding:'utf8'}).trim();
}
async function stage(name,fn){
  const begin=performance.now();
  const result=report.stages[name]={passed:false};
  try { await fn(result); result.passed=true; }
  finally { result.seconds=seconds(begin); console.log(name,JSON.stringify(result)); }
}
function readSamples(){
  report.baseline=baseline();
  report.archiveSHA256=sha256(fs.readFileSync(input));
  assert.equal(report.archiveSHA256,'d5d2cc84f4235331f86de8d6c7d560bd63e40209b63fc92f8d2c70fc5eade42d');
  // Read only pinned, known fixture bytes into memory. Do not extract files or run archive code.
  const bundle=JSON.parse(execFileSync('python3',['-I','-B','-c',String.raw`
import sys,base64,json,re,zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    selected=[i for i in z.infolist() if re.fullmatch(r'[^/]+/chats/whatsapp/[^/]+\.txt',i.filename)]
    assert len(selected)==5 and all(i.file_size<=200000 for i in selected)
    print(json.dumps(dict(python=sys.version.split()[0],files=[
        [i.filename.rsplit('/',1)[1],base64.b64encode(z.read(i)).decode('ascii')] for i in selected])))
`,input],{encoding:'utf8'}));
  report.python=bundle.python;
  const files=bundle.files.map(([name,data])=>({name,mimeType:'text/plain',buffer:Buffer.from(data,'base64')}));
  const counts={'lorem-2000.txt':2000,'lorem-merge-part1.txt':300,'lorem-merge-part2.txt':300,'lorem.txt':500,'pokemon.txt':18};
  assert.deepEqual(files.map(f=>f.name).sort(),Object.keys(counts).sort());
  const records=new Map();
  // The pinned fixtures have one timestamp per nonblank line. Pokemon begins with two system records.
  for(const file of files){
    const lines=file.buffer.toString('utf8').trimEnd().split(/\r?\n/);
    const skipped=file.name==='pokemon.txt'?2:0;
    assert.equal(lines.length,counts[file.name]+skipped);
    if(skipped){
      assert(lines[0].includes('end-to-end encrypted'));
      assert(!lines[1].includes(': '));
    }
    const rows=lines.slice(skipped).map(line=>{
      const m=/^(?:\[[^\]]+\] |[\d.-]+, \d+:\d+ - )([^:]+): (.+)$/.exec(line);
      assert(m);
      return {sender:m[1],text:m[2].trim(),group:file.name.slice(0,-4)};
    });
    records.set(file.name,{rows,skipped});
  }
  report.sourceBytes=files.reduce((n,f)=>n+f.buffer.length,0);
  report.expected={files:5,records:3120,messages:3118,skipped:2};
  return {files,records};
}
async function run(){
  const {files,records}=readSamples();
  const data = fs.mkdtempSync(path.join(os.tmpdir(), 'chatradar-qa19-'));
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
    p.setDefaultTimeout(12000);
    const errors=[];
    p.on('pageerror',e=>errors.push(e.name));
    await p.route('**/*', route=>route.request().url().startsWith(origin)?route.continue():route.abort());
    const L=q=>p.locator(q);
    const click=q=>L(q).first().click();
    const shown=q=>L(q).first().waitFor();
    const nav=key=>click('.side [data-act="nav"][data-id="'+key+'"]');
    report.chrome=browser.version();
    let uploads=0;
    p.on('request',r=>{if(r.url()===origin+'api/import'&&r.method()==='POST')uploads++;});
    const dismiss=async()=>{
      await p.keyboard.press('Escape');
      await L('dialog[open]').waitFor({state:'hidden'});
    };
    const count=async()=>{
      const m=(await L('#matches>.quiet').textContent()).match(/共 ([\d,]+) 条/);
      assert(m);
      return Number(m[1].replaceAll(',',''));
    };
    await p.goto(origin);
    await shown('.hero');
    for(const repeat of [false,true]){
      await stage(repeat?'replay':'import',async r=>{
        const before=uploads;
        await click('.top [data-act="import"]');
        await L('#files').setInputFiles(files);
        assert.equal(await L('.uploadrow').count(),5);
        assert(await L('[name="consent"]').evaluate(el=>el.required&&!el.checked));
        await L('[name="consent"]').check();
        const sent=performance.now();
        await click('#importgo');
        await shown('.importline');
        r.submitToReceiptSeconds=seconds(sent);
        r.requests=uploads-before;
        r.files=await L('.importline').count();
        r.errors=await L('.importline .bad').count();
        r.added=r.duplicates=r.skipped=0;
        r.perFile={};
        for(const line of await L('.importline').all()){
          const name=await line.locator('b').textContent();
          assert(records.has(name));
          const m=/新增 (\d+) 条 · 重复 (\d+) 条 · 跳过 (\d+) 条/.exec(await line.locator('p').textContent());
          if(!m)continue;
          const [added,duplicates,skipped]=m.slice(1).map(Number);
          r.perFile[name]={added,duplicates,skipped};
          r.added+=added;r.duplicates+=duplicates;r.skipped+=skipped;
        }
        assert.equal(r.requests,1);
        assert.equal(r.files,5);
        assert.equal(r.errors,0);
        for(const [name,{rows,skipped}] of records)assert.deepEqual(r.perFile[name],
          {added:repeat?0:rows.length,duplicates:repeat?rows.length:0,skipped});
        await click('.modalfoot [data-act="close"]');
        await shown('.hero');
        assert.match(await L('.workspace').innerText(),/我的空间/);
      });
    }
    await stage('source',async r=>{
      await p.reload();
      await shown('.hero');
      await click('.topic h3 button');
      await shown('.evidence .result');
      r.dailyEvidence=await L('.evidence .result').count();
      assert.equal(r.dailyEvidence,1);
      await click('.evidence .result');
      await shown('.focused');
      const latest=records.get('lorem-merge-part2.txt').rows.at(-1);
      assert((await L('.focused p').textContent())===latest.text);
      assert((await L('.focused b').textContent())===latest.sender);
      assert((await L('dialog h3').textContent())===latest.group);
      assert((await L('.focused time').textContent()).startsWith('2020-09-10'));
      await dismiss();
    });
    await stage('search',async r=>{
      await nav('search');
      r.totalAfterReplayAndReload=await count();
      assert.equal(r.totalAfterReplayAndReload,3118);
      await L('#q').fill('lorem-2000');
      r.groupMatches=await count();
      assert.equal(r.groupMatches,2000);
      assert.equal(await L('#matches .result').count(),30);
      await click('#matches [data-act="more"]');
      await L('#matches .result').nth(59).waitFor();
      r.loaded=await L('#matches .result').count();
      assert.equal(r.loaded,60);
      assert.equal(new Set(await L('#matches .result').evaluateAll(nodes=>nodes.map(n=>n.dataset.id))).size,60);
      await L('#q').fill('qa19-no-such-group-123456');
      await shown('#matches .empty');
      assert.equal(await count(),0);
      const all=[...records.values()].flatMap(x=>x.rows);
      r.verifiedFiles=0;
      for(const {rows} of records.values()){
        const row=rows.find(a=>a.text.length>16 && all.filter(b=>b.text.toLowerCase().includes(a.text.toLowerCase())).length===1);
        assert(row);
        await L('#q').fill(row.text);
        assert.equal(await count(),1);
        assert.equal(await L('#matches .result').count(),1);
        await L('#matches .result').press('Enter');
        await shown('.focused');
        assert((await L('.focused p').textContent())===row.text);
        assert((await L('.focused b').textContent())===row.sender);
        assert((await L('dialog h3').textContent())===row.group);
        await dismiss();
        r.verifiedFiles++;
      }
      assert.equal(r.verifiedFiles,5);
    });
    await stage('mobile',async r=>{
      await p.setViewportSize({width:320,height:640});
      await L('#q').fill('lorem-2000');
      await shown('#matches .result');
      r.width=await p.evaluate(()=>document.documentElement.scrollWidth);
      assert(r.width<=320);
      await click('#matches .result');
      await shown('.focused');
      assert(await L('dialog[open]').evaluate(el=>el.scrollWidth<=el.clientWidth));
      await dismiss();
      r.pageErrors=errors.length;
      assert.equal(r.pageErrors,0);
    });
    assert.equal(baseline(),report.baseline);
  } finally {
    if (browser) await browser.close();
    if (service.exitCode===null && !service.signalCode){
      const stop=once(service,'exit');
      service.kill('SIGTERM');await stop;
    }
    fs.rmSync(data,{recursive:true,force:true});
  }
}
run().then(()=>{report.passed=true;}).catch(e=>{
  // A failing assertion or Playwright error could contain message text. Retain only its code location.
  report.failure={type:e.name,line:e.stack?.match(/corpus_browser\.cjs:(\d+)/)?.[1]||null};
  process.exitCode=1;
}).finally(()=>{
  report.seconds=seconds(started);
  fs.writeFileSync(path.join(lab,'browser.json'),JSON.stringify(report,null,2)+'\n');
  console.log('AC-19',report.passed,report.seconds,'seconds',report.failure||'');
});
