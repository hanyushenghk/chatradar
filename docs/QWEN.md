# ChatRadar 离线简报

这台 Apple Silicon Mac 的项目目录已经包含通过校验的离线文件，无须重复下载。模型、推理程序及压缩包位于本项目的 `.local/offline/`，合计约 546 MB，未纳入 Git。程序不改系统设置，不运行额外的模型服务器。仅在生成简报时启动 CPU 推理进程。

## 选择和运行

- `digest.py` 先检查显式指定的 `CHATRADAR_MODEL`。设置后仅尝试该 Ollama 模型。未设置时优先使用 `local_qwen.py`，未安装 Qwen 才进入 [Apple 适配器](LOCAL_MODEL.md)。不就绪、校验失败或整份结果无法核对时，返回带来源的规则摘录。
- 用户手动请求或明确开启定时摘要后才处理消息。采样限制为当日 4 个议题、每个 3 条。Qwen 对每条消息最多读取 260 字。程序用代称代替作者和群名，正文仍可能包含身份信息。正文通过标准输入传给本机进程。进程无模型工具调用能力，单次推理超时为 22 秒。定时报告会在本机明文保存摘要和部分原话。
- 点击「偏好设置 → 检测模型」或从 chatradar 目录执行 `python3 -B -c 'import digest; print(digest.status())'`。测试真实离线推理可执行 `python3 -B -m unittest discover -s tests -p test_digest.py -v`。未安装 Qwen 时，真实模型用例标记为跳过。

## 仅在新的 Apple Silicon Mac 恢复

来源为 [Qwen2.5 0.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) 的固定修订和 [llama.cpp b13638](https://github.com/ggml-org/llama.cpp/releases/tag/b13638) 的 macOS arm64 包。下列命令在空白项目副本的 chatradar 目录运行，已有离线目录时自动停止。需要联网下载，首次下载约 509 MB。保留压缩包供运行时校验。

```sh
(
  set -eu
  umask 077
  mkdir -p .local
  mkdir .local/offline
  cd .local/offline
  curl -fL -o qwen.gguf https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf
  curl -fL -o llama-b13638.tar.gz https://github.com/ggml-org/llama.cpp/releases/download/b13638/llama-b13638-bin-macos-arm64.tar.gz
  shasum -a 256 -c - <<'CHECKSUMS'
74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db  qwen.gguf
39eb218b6bc096a6697427407d19c45969eb9e2f7eb4e1d1bb767f7807746c0a  llama-b13638.tar.gz
CHECKSUMS
  tar -xzf llama-b13638.tar.gz 'llama-b13638/llama-completion' 'llama-b13638/*.dylib' 'llama-b13638/LICENSE'
)
```

校验失败时不要执行下载的程序。运行目录仅允许当前用户写入，文件和动态库需与固定压缩包相符。换用其他版本时须单独复核兼容性，更新校验信息并重新验收。停止服务会停止新的定时处理。请勿将整个 `.local/` 拷贝到公共位置，其中还可能包含本机的导入资料。
