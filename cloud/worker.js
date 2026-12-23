// No API server. Data arrives by structured clone, never as Python source.
import {loadPyodide} from './engine/pyodide.mjs';

async function init() {
  const [python, files] = await Promise.all([
    loadPyodide({indexURL:new URL('./engine/',import.meta.url).href}),
    fetch('./business.json').then(r=>{
      if(!r.ok)throw Error('Missing browser runtime');
      return r.json();
    })
  ]);
  const base='/home/pyodide/chatradar';
  python.FS.mkdirTree(base+'/src');
  for(const [file,source] of Object.entries(files)){
    if(!/^(src\/)?[a-z_]+\.py$/.test(file))throw Error('Unexpected module');
    python.FS.writeFile(base+'/'+file,source);
  }
  python.runPython("import sys\nsys.path.insert(0, '/home/pyodide/chatradar')\nfrom runtime import dispatch");
  return python.globals.get('dispatch');
}

const ready=init();
self.onmessage=async event=>{
  const {id,request}=event.data;
  try{
    const dispatch=await ready;
    self.postMessage({id, result:JSON.parse(dispatch(JSON.stringify(request)))});
  }catch(error){
    // A failed startup can be retried by a fresh worker. Never log a user's request.
    self.postMessage({id, failed:true});
  }
};
