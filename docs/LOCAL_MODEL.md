# AC-14 · Apple 设备端模型和本机 Ollama

本文记录 `provider.py` 及 `native/LocalModel.swift` 两个适配组件。整份简报由 `digest.py` 统一调度。开发验收仅使用两个虚构群的样例，不操作真实账号或更改系统设置。

## 适配器选择

1. 如果启动进程指定 `CHATRADAR_MODEL`，本适配器只探测已配置的本机 Ollama。沿用 `ai.py`，通过 127.0.0.1:11434 的 `/api/show` 核对本地 GGUF 并拒绝远程模型标识，生成前再次核实。模型已经安装、服务可信且禁用云端能力时才适合交给它个人资料。服务端可能接触正文，需要由用户控制和信任。配置错误不会自动换用 Apple。
2. 如果未指定模型名，在 macOS 26 或以上尝试 Swift 助手。它只使用 [Apple 设备端 SystemLanguageModel](https://developer.apple.com/documentation/foundationmodels/systemlanguagemodel)，逐次检查可用性和中文支持。每次创建独立会话，不配置工具或远程模型，不主动下载模型或修改 Apple 智能开关。
3. `status()` 返回 `{ready,provider,reason}`。就绪仅说明探测通过。调用 `summarize(messages)` 后得到有效的中文回复才是生成成功。错误以不含聊天正文、密钥或命令行详情的 `ValueError` 报告，由上层处理回退。无自动重试。Apple 探测和生成分别限 25、45 秒。Ollama 通过已有 [本机生成接口](https://docs.ollama.com/api/generate) 适配器执行。

## 数据边界

输入为 1 至 30 条包含 group、sender、at、text 的消息。上层按日期和排除词选择证据。两个适配器均用代称替换群名、发件人，省略消息 ID。正文内的身份信息仍可能存在。Apple 设备端只接收时分、代称和正文，总正文预算为 1,200 字，按条平分。Ollama 沿用原有 6,000 字预算。截取时会在返回的摘要中注明。生成内容需与界面中的来源核对。

Swift 解释器按固定路径读取项目内的源文件，消息经标准输入传入。未将消息放入命令行、模型缓存或日志。勿在不可信代码目录运行。缓存目录须由当前用户持有且禁止其他用户写入。若目录权限错误，先核对目录所有者和用途，不要对整个工作区递归放宽权限。

## 本机验证

在 chatradar 目录执行以下命令。命令只在当前进程有效。Swift 检查需要支持 FoundationModels 的 macOS SDK，首次运行建立编译缓存可能较慢。常规运行由适配器直接调用系统 Swift，项目不分发预编译可执行文件。

```sh
mkdir -p .local/swift-modules
/usr/bin/swiftc -module-cache-path "$PWD/.local/swift-modules" -typecheck native/LocalModel.swift
/usr/bin/swift -module-cache-path "$PWD/.local/swift-modules" native/LocalModel.swift status
python3 -B -c 'import provider; print(provider.status())'
python3 -B -m unittest discover -s tests -p test_provider.py -v
python3 -B -m unittest discover -s tests -p test_ai.py -v
```

如果模型显示就绪，可用下列合成数据测试真实生成。设备关闭 Apple 智能或服务不可达时，预期输出具体原因并停止。

```sh
python3 -B - <<'PY'
import provider

evidence = [
    dict(at="2026-12-23T09:00:00", group="演示甲", sender="甲", text="谁能批量翻译商品图片？"),
    dict(at="2026-12-23T09:15:00", group="演示乙", sender="乙", text="想批量翻译图片，周五看样张。"),
]
try:
    print(provider.summarize(evidence))
except ValueError as exc:
    print(exc)
PY
```

## 2026 年 12 月 23 日验收

- macOS 26.5.2、Apple Silicon、Swift 6.3.3。助手类型检查通过。直接查询系统返回 `appleIntelligenceNotEnabled`，运行助手返回 `{"code":"disabled"}`，Python 探测和两群合成样例均返回“这台 Mac 未开启 Apple 智能。”。这条分支未执行真实模型推理。
- 新增 7 项适配器测试和原有 5 项 Ollama 测试全部通过。成功生成、超时和异常输出使用模拟依赖。测试还核对代称、截断、用户配置优先级、拒绝远程标识、拒绝链接目录及无效源码路径。
- 没有安装 Ollama 或下载 Apple 模型，未改变系统设置。其他本地引擎的验证记录由简报调度模块单独报告。
