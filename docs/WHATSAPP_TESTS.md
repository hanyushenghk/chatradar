# ChatRadar · WhatsApp 公开样本与批量测试

2026 年 12 月 23 日，Mac 本机隔离验证。基线为 `c45d2820`，无 Git 提交。使用 Python 3.9.6、Chrome 159、Qwen2.5 0.5B CPU 离线推理。没有读取用户聊天、连接 WhatsApp 账号、上传语料、发送消息或部署。

**结论**　导入、去重和按日定位通过。默认摘要容易漏掉低频付费意向。附件说明混入文件名，部分年份在前的日期格式会错读。图片识别与语音转写尚未实现。当前版本适合做文字试用，暂不适合承诺“重要消息不会漏”。

## 1　用一条付费意向检验简报

我们把同一份模拟群聊分别在默认设置和添加「装箱清单」关注词后运行。两组都使用本机模型和同一套聊天。2 个群，6 天共 306 条文字，每天 5 个议题各有 10 条，另有 1 条明确表示愿意为保留排版付费。聊天按主题标注，隔离测试选词优先级，未评估无标签聚类准确率。两组结果共 12 份简报。

| 模式 | 完整议题列表含目标 | 摘要取样选中原话 | 简报保留金额和条件 |
| --- | ---: | ---: | ---: |
| 默认 | 6/6 | 0/6 | 0/6 |
| 关注「装箱清单」 | 6/6 | 6/6 | 6/6 |

当前最多选择 4 个议题，每个议题最多 3 条。在这个特意设计的场景中，付费表述未进入默认取样，后续模型无法恢复。建议在完整列表和简报间提供未入选的重要信息入口，给明确付费、截止日和被点名消息单独留出名额。此结果不能外推为一般用户的漏报率。

两份可重放 ZIP 在 `.test-artifacts/wa-lab/demo/`。文本均为中文模拟群聊，附件为从下列素材中复用的 12 张贴纸和 12 个转码语音，语音内容与虚构对话无关联。ZIP 含来源及许可。测试脚本在临时数据目录运行，若在应用中手动导入会写入当前个人空间。

## 2　来源与口径

| 下载来源 | 实际使用的素材 | 说明 |
| --- | --- | --- |
| [whatstk](https://github.com/lucasrodes/whatstk) · [格式表](https://github.com/lucasrodes/whatstk/blob/18b6f67fdd5609961ae08a76719617357548ddc9/whatstk/whatsapp/assets/header_format_support.json) | 5 份示例 TXT，3,120 条带时间戳的记录 | GPL-3.0 仓库，含填充文本和示例对话，主要用于格式验证 |
| [rwhatsapp](https://github.com/JBGruber/rwhatsapp) | ExampleChat.txt 4,547 条，sample.txt 9 条，另有同内容 ZIP | GPL-3.0 仓库。按公开示例处理，未核实真实社群身份。ZIP 不重复计算 |
| [WhatsApp 官方贴纸项目](https://github.com/WhatsApp/stickers) | 46 张 WebP、1 个提示音 | BSD 仓库，取 Android 资源，不重复计算 iOS 副本。贴纸不能代表普通照片或票据 |
| [MGhana-ST](https://huggingface.co/datasets/adwumatech-ai/mghana-st) · [Ashesi 采集说明](https://ashesi-org.github.io/dataset/nlp/ai/whatsapp/speech/2022/05/16/using-whatsapp-speech-dataset.html) | 48 个不重复 WAV，约 221 秒，Akuapem 和 Asanti Twi 各 24 段 | Acquaye 等，MGhana-ST，2025。原始 [Financial Inclusion Speech Dataset](https://github.com/Ashesi-Org/Financial-Inclusion-Speech-Dataset) 为 Asamoah Owusu 等，2022，Ashesi University 与 Nokwary Technologies。[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。经 WhatsApp 收集的提示语录音，发布为 WAV，测试用 Opus 由本机转码 |
| [Free Spoken Digit Dataset](https://github.com/Jakobovski/free-spoken-digit-dataset) | 3,000 个 WAV，6 位发音人，约 1,312 秒 | Jakobovski 与 FSDD 贡献者，[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。普通口述数字，仅补充压力测试。60 条在临时目录转码，未另计样本 |

只下载无需登录可访问的数据。源包与测试数据位于项目下已被 Git 忽略的 `.test-artifacts/wa-lab/`，禁止将整个目录用于公开页面。数据和目录清单中可能含原始发言人、样例文字或录音来源标识，报告只记录汇总结果。未执行下载包中的程序。归档版本和校验摘要见 [下载脚本](../tests/corpus_fetch.py)。

## 3　验收结果

| 项目 | 操作与实测 | 判定 |
| --- | --- | --- |
| AC-17 服务层容量 | 20 群 × 100 天 × 50 条。10 TXT 和 10 ZIP，首次新增 100,000 条耗时 0.9329 秒，重放 0.9790 秒，新增 0。重开 100,000 条 ID 唯一，调度重试只生成一份千条日报。单批 21 文件、单文件 50,001 条、累计 100,001 条均拒绝且存储未变 | 通过。计时只含本机 Store 调用，不含浏览器或模型 |
| AC-18 混合媒体 | iOS、Android 两种模拟导出共 22 个混合 ZIP，保留 44 条文字，跳过 6,406 次附件引用，重放新增 0。22 个纯附件包、4 个超 8 MiB 包、3,203 次直接二进制输入均拒绝，符合现有范围 | 文字保留通过，图片和语音内容未分析 |
| AC-18 编解码 | 使用 macOS afconvert 将 48 段 Twi 和 60 段口述数字编码，再封装 Ogg Opus。108/108 文件头、解码和时长检查通过 | 外部测试工具验证，应用未做语音识别 |
| AC-18 带说明图片 | 46 张贴纸 × 2 格式，说明保留 92/92，92 份规则日报均混入附件名及标识。无对外发送 | **失败**。隔离补丁通过，见下文 |
| AC-19 浏览器 | 5 个 whatstk 文件一次上传，新增 3,118 条、跳过 2 条。重放新增 0，刷新后检索结果 3,118。每个文件抽查 1 条，群名、发言人和原文相符。320px 页面、分页、键盘和简报跳转通过 | 通过。与 AC-20 共用 5 份文件 |
| AC-20 公开语料 | 7 份 TXT 共 7,676 条时间戳。保留 6,992 条，含 174 条多行文字。跳过 679 条媒体占位、2 条加密通知和 3 条无发言人记录。重复导入新增 0，同一示例换 ZIP 再导入识别 6 条重复 | 通过。615 个日期逐日检查，6,992 个来源 ID 均在对应日期 |
| AC-20 AI 简报 | 从 ExampleChat 选最活跃的 10 天，899 条可用消息中选中 100 条证据。40 个重点议题中 27 个返回模型摘要，13 个退回摘录。平均生成约 1.81 秒/天 | 来源 ID 均存在、无跨日错指。未做逐句语义评分，不能将生成比例当准确率 |
| AC-20 日期兼容 | 用 96 种模板分别生成两位与四位年份，192 例各 2 条。120 例都正确，24 例把两位年开头的年/月/日误解为日/月/年，48 例罕见的年/日/月只导入 1 条 | **兼容风险**。此为扩展格式探测，7 份公开样例的已导入时间均与独立解析相符 |
| AC-21 关注词对照 | 同一组模拟输入，是否设置关注词影响低频需求是否入选 | **存在漏报风险**，见第 1 节 |

附件引用的 6,406 次由两种导出格式复用 3,203 个文件实例产生。实例含 46 张贴纸、1 个提示音、3,048 个原始录音和 108 个由原始录音转换的 Opus。转码和重复导入不额外计作新素材。

## 4　修复对照与复测

候选补丁仅应用到临时副本，指纹 `5f879f4b`。原 8 个导入用例加 7 个补丁用例全部通过。独立 QA 再用完整媒体套件复测。92/92 保留说明，0/92 带出文件名。原始内容指纹保持不变，重复导入旧数据新增 0，历史正文与旧日报中的文件名不会自动消失。当前运行的版本未套用补丁。

在 chatradar 目录运行下列命令。下载脚本可使用本机缓存。媒体测试需 macOS 音频工具，AI 测试依赖本机 Qwen，浏览器测试需要 Chrome 与 Playwright。原版媒体测试发现文件名问题会返回退出码 1，其余独立脚本可继续运行。

```sh
python3 -B tests/corpus_fetch.py
python3 -B tests/corpus_load.py
node tests/corpus_browser.cjs
python3 -B tests/corpus_public.py
python3 -B tests/corpus_signals.py
python3 -B tests/corpus_media.py
python3 -B tests/candidates/test_caption_candidate.py
```

脱敏结果保存在 [本次测试快照](wa-lab/) 中。工作区没有部署或修改个人资料。
