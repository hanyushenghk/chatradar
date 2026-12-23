// Run after npm run build. No network outside this ephemeral origin, no personal input.
'use strict';
const fs=require('node:fs');
const http=require('node:http');
const path=require('node:path');
const os=require('node:os');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict');
const {chromium}=require(require.resolve('playwright',{paths:[__dirname,
  path.join(os.homedir(),'.cache/codex-runtimes/codex-primary-runtime/dependencies/node')]}));
const root=path.resolve(__dirname,'..');
const dir=path.resolve(process.argv[2]||path.join(root,'dist'));
const headers=JSON.parse(fs.readFileSync(path.join(root,'vercel.json'))).headers[0].headers;
const archive=path.join(root,'examples','跨境采购群示例.zip');
const tests=[
  ['receipt.png',/128\.50/],['order.jpg',/HK[- ]?2048/i],['screen.png',/报价/],
  ['en.opus',/200|hundred/i],['zh.opus',/2000|2,000|两千|兩千|二千/]
];
const chrome=process.env.CHROME_BIN||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const requests=[],errors=[];
const server=http.createServer((req,res)=>{
  for(const {key,value} of headers)res.setHeader(key,value);
  if(req.url==='/'){
    res.setHeader('Content-Type','text/html');
    return res.end('<!doctype html><title>Media smoke test</title>');
  }
  if(req.url==='/favicon.ico'){res.statusCode=204;return res.end();}
  const file=path.resolve(dir,'.'+req.url);
  if(!file.startsWith(dir+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){
    errors.push(req.url);res.statusCode=404;return res.end();
  }
  res.setHeader('Content-Type',({'.js':'text/javascript','.wasm':'application/wasm','.json':'application/json'})[path.extname(file)]||'application/octet-stream');
  res.setHeader('Content-Length',fs.statSync(file).size);
  fs.createReadStream(file).pipe(res);
});
async function test(){
  await new Promise(done=>server.listen(0,'127.0.0.1',done));
  const url='http://127.0.0.1:'+server.address().port+'/';
  let browser;
  try {
    browser=await chromium.launch({headless:true,executablePath:fs.existsSync(chrome)?chrome:undefined});
    const page=await browser.newPage();
    page.on('pageerror',e=>errors.push(e.message));
    page.on('console',m=>{if(m.type()==='error')console.error(m.text().slice(0,180));});
    await page.route('**/*',route=>{
      const req=route.request();
      if(req.method()!=='GET'||!req.url().startsWith(url)){
        errors.push('Unexpected network request');return route.abort();
      }
      requests.push(req.url().slice(url.length));return route.continue();
    });
    await page.goto(url);
    const results=[];
    for(const [file,expected] of tests){
      const job={kind:file.endsWith('.opus')?'audio':'image',language:'auto',
        base64:execFileSync('unzip',['-p',archive,file]).toString('base64')};
      const result=await page.evaluate(async job=>{
        try{return await (await import('/media.js')).recognize(job);}catch(e){return 'Failed: '+e.message;}
      },job);
      console.log(file, result.slice(0,155));results.push(expected.test(result));
    }
    const invalid=await page.evaluate(async()=>{
      try{await (await import('/media.js')).recognize({kind:'audio',base64:'AAAA'});return false;}catch{return true;}
    });
    console.log('Blocked malformed audio:',invalid,'requests:',requests.length,'errors:',errors);
    assert(invalid);
    assert.deepEqual(errors,[]);
    assert(results.every(Boolean),'Missing expected fields in example media');
  }finally{
    if(browser)await browser.close();
    server.close();
  }
}
test().catch(e=>{console.error(e);process.exitCode=1;});
