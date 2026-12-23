// Construct a static website from an explicit list. Never publish the project root.
import {execFileSync} from 'node:child_process';
import {cpSync, existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, writeFileSync} from 'node:fs';
import {join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = fileURLToPath(new URL('../',import.meta.url));
process.chdir(root);
const out = resolve('dist');
const coreOnly = process.argv.includes('--core-only');
function read(file) {
  if (realpathSync(file) !== resolve(file)) throw Error('Unexpected source link: '+file);
  return readFileSync(file,'utf8');
}
function copy(file, dest){
  if(realpathSync(file) !== resolve(file))throw Error('Unexpected source link: '+file);
  cpSync(file,join(out,dest));
}
// Only replace previous builds in this project's generated directory.
if (existsSync(out)) {
  if (realpathSync(out)!==out || !existsSync(join(out,'engine','pyodide-lock.json'))) {
    throw Error('dist exists and is not a ChatRadar build');
  }
  const {rmSync}=await import('node:fs');
  rmSync(out,{recursive:true});
}
mkdirSync(join(out,'engine'),{recursive:true});
for (const name of ['pyodide.mjs','pyodide.asm.js','pyodide.asm.wasm','pyodide-lock.json','python_stdlib.zip']){
  copy('node_modules/pyodide/'+name,'engine/'+name);
}
const pages = 'actions app art components dashboard dialog digest events format icons import-dates import-dialog import-model important messages-model messages reports-model reports settings-form settings shell state sync topics'.split(' ');
for (const file of [...pages.map(s=>s+'.js'),'favicon.svg','style.css']) copy('web/'+file,file);
const html=read('web/index.html').replace('<html lang="zh-CN">','<html lang="zh-CN" data-platform="browser">');
if(!html.includes('data-platform="browser"'))throw Error('Missing web platform marker');
writeFileSync(join(out,'index.html'),html);
copy('examples/跨境采购群示例.zip','sample.zip');
copy('cloud/api.js','api.js');
copy('cloud/worker.js','worker.js');
const python = {};
for (const name of ['demo','engine','priority','importer','recognition','webhook','digest']) {
  python[name+'.py']=read(name+'.py');
}
for (const name of ['__init__','contracts','domain','http','imports','inbox','reports','storage','store','views']){
  python['src/'+name+'.py']=read('src/'+name+'.py');
}
python['runtime.py']=read('cloud/runtime.py');
writeFileSync(join(out,'business.json'),JSON.stringify(python));
if(!coreOnly){
  copy('cloud/media.js','media.js');
  execFileSync(process.execPath,['cloud/prepare-media.mjs',out],{stdio:'inherit'});
}
console.log('ChatRadar static build:',Object.keys(python).length,'Python modules,',readdirSync(out).length,'entries',coreOnly?'(local core test only)':'');
