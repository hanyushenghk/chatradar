# AC-23 离线语音转写

在 chatradar 目录运行 `/usr/bin/python3 -B scripts/setup_speech.py`。本机方案针对 Apple Silicon、macOS 14 及以上、Apple 命令行工具的 Python 3.9。首次安装联网下载约 200 MB，已有文件保留并校验。无需 API 密钥，不往系统 Python 安装包。

- 模型来自 [whisper.cpp 多语言 small-q5_1](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-small-q5_1.bin)，190,085,487 字节。
- CPU 推理使用 [pywhispercpp 1.5.1](https://pypi.org/project/pywhispercpp/1.5.1/) 的原生扩展和 [NumPy 2.0.2](https://pypi.org/project/numpy/2.0.2/)，约 33 MiB。只装这两个散列锁定的 wheel，未调用会下载模型的 Python 封装。依赖和模型放在已忽略的 `.local/speech/`，文件身份或时间戳变化时重新校验。
- `speech.status()` 返回 `ready, provider, reason`。校验失败或缺少安装时停用。它不保证系统能解码每种音频，尤其在禁用系统音频服务的沙箱中。
- `speech.transcribe(raw, suffix, language="auto")` 返回文本。允许 auto、zh、en、es、pt、fr、de、ja、ko、ar、hi、ru、it。调用 macOS afconvert 转单声道 16 kHz，再以隔离子进程执行 Whisper。单次最多 8 MiB、180 秒，解码上限 12 秒，解码加识别上限 55 秒。每进程同一时间只做一次推理。
- 解码失败、静音、超限、超时或组件忙时抛出简短中文 ValueError，不记录内容，也不重试或转交云端。临时文件只含随机目录下的固定文件名，退出时清理。临时目录不长期保存原始录音。导入后的文字由原有应用存储。
- 模型可能输出繁体字、近音字和错币种。短句、噪音或语言混合时可能判断错语种。涉及付款或截止日，请回听确认。

## 验证与样例

从 chatradar 目录运行。命令覆盖已有的隔离测试夹具，使用虚构的报价内容。

```sh
mkdir -p .test-artifacts/v3
/usr/bin/say -v Samantha -r 155 -o .test-artifacts/v3/en.wav --file-format=WAVE --data-format=LEI16@16000 'Please send me a quote by Friday. Our budget is two hundred dollars.'
/usr/bin/say -v Tingting -r 165 -o .test-artifacts/v3/zh.wav --file-format=WAVE --data-format=LEI16@16000 '请在星期五之前确认报价。我们的预算是两千美元。'
/usr/bin/python3 -B tests/test_speech.py -v
/usr/bin/python3 -B - <<'PY'
import speech, sys, tempfile
from pathlib import Path
sys.path.insert(0, 'tests')
from corpus_media import transcode
base = Path('.test-artifacts/v3')
with tempfile.TemporaryDirectory() as temp:
    for lang in ('en', 'zh'):
        raw, _ = transcode((base / (lang+'.wav')).read_bytes(), temp)
        (base / (lang+'.opus')).write_bytes(raw)
        print(lang, speech.transcribe(raw, '.opus'))
PY
```

本机实测 WAV、Ogg Opus、M4A、AAC 的两段虚构语音均包含预期金额 $200 和 2000 美元。Opus 自动识别和手选语言均通过。MP3 未用真实文件验证。这是两段合成语音的功能验收，不能推算真实群聊准确率。
