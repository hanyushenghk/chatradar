# AC-24 本机图片文字识别

[Apple Vision](https://developer.apple.com/documentation/vision/recognizing-text-in-images) 在 Mac 上读取简体中文、繁体中文和英语文字，不需要云端 API、账号或额外模型下载。已在 Apple Silicon、macOS 26.5.2 上实测。需安装 Apple 命令行工具，并允许当前进程使用系统图像识别服务。

## 使用

- `image_text.status()` 返回 `ready, provider, reason`。首次调用会用 swiftc 编译 `native/ImageText.swift`，再用空白图验证系统识别服务能启动。编译最多等待 75 秒。模块缓存保留在 `.local/ocr/swift/`，程序在当前进程内复用编译的私有副本，正常退出后清理。检测失败时 60 秒后可重试。
- `image_text.recognize(raw, suffix, language="auto")` 接收图片字节和后缀，返回分行文本。语音语言设置不影响识别。通过标准输入传给独立进程，不传原始文件名，不保存输入或在日志输出识别文本。
- 支持 PNG、JPEG、TIFF、HEIC、HEIF、WebP 对应扩展名。实际解码受当前系统支持范围限制。要求单帧、格式与后缀一致，最多 8 MiB、2400 万像素、单边不超过 12000 像素。按方向校正，长边最多取 3072 像素，单张文字识别最多 20 秒。
- 超限、损坏、未识别到文字或处理中会抛出脱敏中文 ValueError。没有自动重试、云端转发或付款动作。App 的原有存储可能保留导入后的文字。OCR 可能漏字，付款金额、订单号和日期仍应与原图复核。

## 本机验证

在 chatradar 目录执行。夹具程序使用本地排版生成三张虚构示例，重复运行会更新对应测试文件。

```sh
mkdir -p .local/ocr .test-artifacts/v3
/usr/bin/swift -module-cache-path .local/ocr/swift tests/ImageFixtures.swift
CHATRADAR_TEST_VISION=1 /usr/bin/python3 -B tests/test_image_text.py -v
```

不设 CHATRADAR_TEST_VISION 时只运行模拟和参数校验。系统服务可用时，6 个测试覆盖真实识别、空白、损坏、过大、扩展名不匹配、无效输出和模拟超时。

| 样例 | 已核实字段 |
| --- | --- |
| receipt.png | Total USD 128.50 |
| order.jpg | 订单号 HK-2048，付款截止 2026/12/30 |
| screen.png | 请回复报价，可以在周五之前发给我吗？ |

另用同一收据的 TIFF、HEIC、WebP 副本，均读到 128.50。HEIF 独立编码、多页文档、手机倾斜拍摄和手写文字未做准确率验证。
