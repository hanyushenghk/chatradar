// Imported only after an authorized import selected a recognizer. Models and
// workers come from the same origin. Never treat attachment bytes as a URL.
const assets = new URL('./media/', import.meta.url).href;
const fail = () => new Error('浏览器未能完成识别，请检查格式和网络后再次导入。');
let speechWorker, ocrWorker, speechIdle, ocrIdle;
const stopSpeech = () => {
  clearTimeout(speechIdle);
  speechWorker?.terminate();
  speechWorker = null;
};
const stopOcr = () => {
  clearTimeout(ocrIdle);
  ocrWorker?.terminate();
  ocrWorker = null;
};

let transcriber;
if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  self.onmessage = async ({data:{samples, language}}) => {
    try {
      if (!transcriber) {
        const {env, pipeline} = await import('./media/transformers.min.js');
        env.allowRemoteModels = false;
        env.allowLocalModels = true;
        env.localModelPath = assets;
        env.useBrowserCache = false;
        env.backends.onnx.wasm.wasmPaths = assets;
        env.backends.onnx.wasm.numThreads = 1;
        transcriber = await pipeline('automatic-speech-recognition', 'whisper-tiny', {quantized:true});
      }
      const transcript = await transcriber(samples, {
        language:language === 'auto' ? null : language, task:'transcribe',
        chunk_length_s:30, stride_length_s:5
      });
      self.postMessage(transcript.text);
    } catch {
      self.postMessage(null);
    }
  };
}

async function speech(bytes, language) {
  const decoder = new OfflineAudioContext(1, 1, 16000);
  const audio = await decoder.decodeAudioData(bytes.buffer);
  if (!(audio.duration > 0 && audio.duration <= 180) || audio.sampleRate !== 16000) throw fail();
  const samples = new Float32Array(audio.length);
  for (let c=0; c<audio.numberOfChannels; ++c) {
    const channel = audio.getChannelData(c);
    for (let i=0; i<samples.length; ++i) samples[i] += channel[i] / audio.numberOfChannels;
  }
  if (!samples.some(n=>Math.abs(n) > 0.001)) throw fail();
  clearTimeout(speechIdle);
  speechWorker ??= new Worker(import.meta.url, {type:'module'});
  const text = await new Promise((resolve,reject)=>{
    speechWorker.onmessage = event => event.data === null ? reject(fail()) : resolve(event.data);
    speechWorker.onerror = () => reject(fail());
    speechWorker.postMessage({samples,language},[samples.buffer]);
  });
  speechIdle = setTimeout(stopSpeech, 60000);
  return text;
}

async function image(bytes) {
  const bitmap = await createImageBitmap(new Blob([bytes]));
  let canvas;
  try {
    if (bitmap.width*bitmap.height > 40000000) throw fail();
    const ratio = Math.min(1, 3000 / Math.max(bitmap.width, bitmap.height));
    canvas = document.createElement('canvas');
    canvas.width = Math.round(bitmap.width*ratio);
    canvas.height = Math.round(bitmap.height*ratio);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0,0,canvas.width,canvas.height);
    ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
  } finally { bitmap.close(); }
  clearTimeout(ocrIdle);
  if (!ocrWorker) {
    const {default:Tesseract} = await import('./media/tesseract.esm.min.js');
    ocrWorker = await Tesseract.createWorker(['chi_sim','eng'], Tesseract.OEM.LSTM_ONLY, {
      workerPath:assets+'worker.min.js', corePath:assets, langPath:assets.slice(0,-1),
      cacheMethod:'none', workerBlobURL:false, errorHandler:()=>{}
    });
    await ocrWorker.setParameters({tessedit_pageseg_mode:Tesseract.PSM.SPARSE_TEXT});
  }
  const {data:{text}} = await ocrWorker.recognize(canvas);
  ocrIdle = setTimeout(stopOcr,60000);
  return text.replace(/(\p{Script=Han})[ \t]+(?=\p{Script=Han})/gu,'$1');
}

async function processJob({kind, base64, language='auto'}) {
  if (!['image','audio'].includes(kind) || !base64 || base64.length>11184812) throw fail();
  const data = atob(base64);
  const bytes = new Uint8Array(data.length);
  for (let i=0; i<data.length; ++i) bytes[i] = data.charCodeAt(i);
  let timer;
  try {
    const text = await Promise.race([
      kind==='image' ? image(bytes) : speech(bytes,language),
      new Promise((_,reject)=>{timer = setTimeout(()=>reject(fail()),180000);})
    ]);
    if (typeof text!=='string' || !text.trim() || text.length>16000 || text.includes('\0')) throw fail();
    return text.trim();
  } catch {
    if (kind==='image') stopOcr();
    else stopSpeech();
    throw fail();
  } finally {clearTimeout(timer);}
}

// Serialize work even if the caller submits several attachments together.
let queue = Promise.resolve();
export function recognize(job) {
  const result = queue.then(()=>processJob(job));
  queue = result.then(()=>{},()=>{});
  return result;
}
