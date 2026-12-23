// Build-only. Pin model revisions and file hashes and serve the runtime from this origin.
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {isAbsolute, join} from 'node:path';
import {fileURLToPath} from 'node:url';

if (!process.argv[2] || !isAbsolute(process.argv[2])) throw Error('Expected an absolute static output directory');
const out = join(process.argv[2], 'media');
const source = fileURLToPath(new URL('./media-package/', import.meta.url));
const revision = '5332fcc35e32a33b86612b9a57a89be7906102b1';
const hashes = {
  'config.json': '2b2e4e519084e0ea028b19b153f95202735a971870d6844aa26e559edd292e94',
  'generation_config.json': '68ac791fcb4999461a313472125042934656240ba1cba7d1c2627fcbb19ac24c',
  'preprocessor_config.json': 'a6a76d28c93edb273669eb9e0b0636a2bddbb1272c3261e47b7ca6dfdbac1b8d',
  'tokenizer.json': '27fc476bfe7f17299480be2273fc0608e4d5a99aba2ab5dec5374b4482d1a566',
  'tokenizer_config.json': '2a4c4281cf9f51ac6ccc406fdc711a087afe6530f671fa7b80953edc498275ce',
  'onnx/encoder_model_quantized.onnx': 'fd9d995b9dcb0520f0dbf6cf68651af639fc385f594d9d876e69ca2802dc438e',
  'onnx/decoder_model_merged_quantized.onnx': '6c0c125986b007d2e3734bec84c18bda0152071b90b87fadac6d7764499927a0'
};
async function download([file, sha256]) {
  const url = 'https://huggingface.co/Xenova/whisper-tiny/resolve/' + revision + '/' + file;
  for (let attempt = 0; ; ++attempt) {
    let bytes;
    try {
      const response = await fetch(url, {signal: AbortSignal.timeout(120000)});
      if (!response.ok || !response.url.startsWith('https:')) throw Error('Model asset unavailable');
      bytes = Buffer.from(await response.arrayBuffer());
    } catch {
      if (attempt === 2) throw Error('Cannot fetch Whisper asset ' + file);
      await new Promise(done => setTimeout(done, 1000 * (attempt + 1)));
      continue;
    }
    if (createHash('sha256').update(bytes).digest('hex') !== sha256) throw Error('Unexpected Whisper asset ' + file);
    writeFileSync(join(out, 'whisper-tiny', file), bytes);
    return;
  }
}

mkdirSync(join(out, 'whisper-tiny', 'onnx'), {recursive: true});
const work = mkdtempSync(join(tmpdir(), 'chatradar-media-build-'));
try {
  for (const file of ['package.json', 'package-lock.json']) copyFileSync(join(source, file), join(work, file));
  execFileSync('npm', ['ci', '--prefix', work, '--ignore-scripts', '--omit=optional', '--no-audit', '--no-fund'], {cwd:work, stdio:'inherit'});
  const copy = (file, target) => copyFileSync(join(work,'node_modules',file), join(out,target));
  for (const file of ['transformers.min.js','ort-wasm-simd.wasm','ort-wasm.wasm']) {
    copy('@xenova/transformers/dist/'+file, file);
  }
  for (const file of ['worker.min.js','worker.min.js.LICENSE.txt','tesseract.esm.min.js','tesseract.min.js.LICENSE.txt']) {
    copy('tesseract.js/dist/'+file, file);
  }
  for (const file of ['tesseract-core-lstm.wasm.js','tesseract-core-simd-lstm.wasm.js']) {
    copy('tesseract.js-core/'+file,file);
  }
  for (const lang of ['eng','chi_sim']) {
    const file = lang+'.traineddata.gz';
    copy('@tesseract.js-data/'+lang+'/4.0.0_best_int/'+file,file);
  }
  copy('tesseract.js/LICENSE.md', 'tesseract-license.txt');
  copy('tesseract.js-core/LICENSE', 'tesseract-core-license.txt');
  copy('@xenova/transformers/LICENSE', 'transformers-license.txt');
  copyFileSync(join(source, 'NOTICE.txt'), join(out, 'NOTICE.txt'));
} finally {
  rmSync(work, {recursive:true,force:true});
}
await Promise.all(Object.entries(hashes).map(download));
console.log('Verified all local media assets.');
