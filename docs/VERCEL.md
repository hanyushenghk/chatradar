# ChatRadar 网页版

[打开网站](https://chatradar.hkcompass.org/) · [下载虚构采购群示例](https://chatradar.hkcompass.org/sample.zip)

## 试用

1. 首次打开需要加载浏览器中的 Python 引擎。默认显示虚构演示。点「导入聊天」，在窗口中下载模拟群聊，选择 ZIP。
2. 按需要分别勾选语音和图片识别，再确认处理权限。浏览器首次识别会按需下载模型，建议使用 Wi-Fi 并保持页面打开。语音支持取决于浏览器能否解码该附件。中英文识别可能误读金额、日期、人名或条款，请核对原件。
3. 查看 2026 年 12 月 22 日的模拟采购消息，筛选商机、报价、付款、截止日期或需回复，点进原文核对。重复导入可复用识别结果。
4. 在「偏好设置」管理日报、关注和个人空间。页面运行时按本地时钟整理，关闭后暂停，下次打开补最近到期的一期。浏览器限制后台运行时，送达可能延后。

## 数据流和使用边界

- 站点仅交付静态文件。浏览器用同源 Pyodide Worker 运行原 Python 解析器、分类、去重和快照逻辑。IndexedDB 保存消息、识别文字、设置与历史日报。读写冲突时拒绝过时更新。原始附件仅在导入时处理。
- 每个站点来源与浏览器配置有各自的本地空间。使用同一个浏览器配置的人能读取资料。无账号同步或云端备份。清除本站数据或使用临时窗口后关闭会导致资料丢失。需要保留的原文件请自行妥善保存。
- 语音使用浏览器版 Whisper Tiny，图片使用 Tesseract 的中英文模型。仅请求固定的同源静态文件。不开摄像头或麦克风。跨群简报显示可核对来源的规则摘录。Mac 本机版另可使用 Qwen、Vision、目录收件和可选的授权企业群回调。
- 网页版需手动提供授权的 WhatsApp 导出包，不会读取个人账号、同步群聊或自动向外发消息。

## 构建和发布

使用 Node 24 或兼容版本。运行 `npm ci` 后执行 `npm run build`。构建脚本使用锁文件，按固定版本和校验值获取模型。静态产物为 `dist/`，仅包含页面、浏览器运行时、业务代码包、许可说明及虚构样例。请勿将聊天、凭据、用户上传文件或本机数据放入此目录。Mac 版本启动方式见 [README](../README.md)。

Vercel 项目使用已连接 GitHub 仓库的 main 分支。构建只发布 dist。发布后检查首页、静态资源类型、无用户数据接口、HTTPS、模拟群聊导入和重放。不在 Vercel 上启用 Python 常驻服务。需要恢复时，在同一项目恢复上一份已验证的可用部署，保持域名指向同一项目。

## 回归命令

Chrome 与 Playwright 在本机可用时，运行以下命令。公开站点验证使用新的隔离浏览器数据和虚构资料。

```sh
npm test
npm run test:browser
npm run build
CHATRADAR_WEB_MEDIA=1 npm run test:cloud
node tests/browser_media_smoke.cjs
CHATRADAR_WEB_URL=https://chatradar.hkcompass.org CHATRADAR_WEB_MEDIA=1 npm run test:cloud
```
