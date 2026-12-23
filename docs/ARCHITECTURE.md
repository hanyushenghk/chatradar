# ChatRadar V0.4 技术架构

2026 年 12 月 23 日 · 单机单用户 · [旧版设计](history/ARCHITECTURE_V01.md) · [回归记录](V04.md)

## 参照的已有项目

| 参照位置 | 用于 ChatRadar 的部分 |
| --- | --- |
| school_application_system/admissions 的 api/gateway.mjs、src/http.mjs、src/store.mjs、src/domain.mjs | 网关处理传输，路由委派业务，工作区协调写入，存储层管理文件。HTTP 和业务验证可独立测试。 |
| school_manager/public 的 app.js、各业务页面和配套的 model 文件 | 浏览器按功能拆分，选择、筛选和格式转换可以脱离页面测试。 |
| leadinginternational 的 worker/tests、worker/public 和 package.json | 把浏览器资源与服务代码分开，使用统一的启动、测试命令。 |

参照的是分层和工程组织。保留 Python 服务、原生浏览器模块、既有页面样式和本机 Mac 识别组件。Node 只用于开发命令和测试，双击启动仍由 Python 完成。云端数据库、身份系统、托管发布和第三方账户均不在本次改动范围。

## 请求经过哪些模块

```text
web/index.html → web/app.js 和各功能模块
    ↓  同源 JSON，附 X-ChatRadar 请求头
api/gateway.py
    ├── api/assets.py       静态文件、固定演示 ZIP
    ├── webhook.py          签名验证及已授权的企业群事件
    └── src/http.py         按请求方法和路径查找操作
           ├── src/imports.py       只读日期预检、逐文件处理、去重和补识别
           └── src/store.py         工作区、权限、锁和任务生命周期
                  ├── src/domain.py     默认值、偏好验证、事件合并
                  ├── src/views.py      浏览器可见状态
                  ├── src/storage.py    本地 JSON 和原子替换
                  ├── src/inbox.py      目录收件及回执
                  └── src/reports.py    定时快照、摘要生成和失效
```

- `server.py` 装配本机服务和定时轮询，保留原有 `Store`、`create_server` 等入口。单实例绑定 127.0.0.1。模块从自己的文件位置定位工作区，启动目录不影响数据位置。
- `src/contracts.py` 定义根路径、空间、请求上限和可向浏览器显示的错误。非预期错误由网关统一处理。普通 API 校验 Host、Origin 和 X-ChatRadar。企业回调保留独立签名与授权路径。
- 静态服务只读取 web 顶层符合命名规则的 JS、CSS、两个 HTML 和站点图标，另提供固定的样例包。新增脚本后需重启本机服务更新资源清单，不应将资料或配置放在 web 目录。
- 已有解析器 `importer.py`、聚类与分类 `engine.py`、`priority.py`、摘要与本机模型适配器保持原路径。语音和图片由 `recognition.py` 根据当次同意的类型调用，解码过程不在状态锁内执行。

## 浏览器端的分工

`web/index.html` 直接加载原生 ES 模块，无需打包。`web/app.js` 只负责绑定事件、启动应用和开启轮询。各页面共用 `state.js` 中的会话状态，`api.js` 负责同源请求与超时，`sync.js` 协调首次加载和刷新。页面组织和交互见 `shell.js`、`events.js` 和 `actions.js`。

| 页面 | 展示与操作 | 可独立测试的逻辑 |
| --- | --- | --- |
| 导入聊天 | `import-dialog.js`、`import-dates.js` | `import-model.js` 校验预检回包，按文件保留日期选择和附件类型 |
| 每日简报和消息 | `dashboard.js`、`important.js`、`messages.js`、`topics.js` | `messages-model.js` 负责检索、媒体来源和上下文过滤 |
| 生成与回看日报 | `digest.js`、`reports.js` | `reports-model.js` 校验来源编号，过滤失效回链，构造导出文本 |
| 偏好设置 | `settings.js`、`settings-form.js` | 由服务端的 `src/domain.py` 最终校验偏好并限制可写字段 |

## 不改变的业务约定

| 操作 | 约束 |
| --- | --- |
| 读取空间 | 每次加载独立快照，响应不包含识别缓存和内部任务。演示数据和个人资料隔离。 |
| 导入 | 授权后先单独预检日期，预检不写盘且不启动模型。歧义必须显式解决。导入持锁时间只覆盖快照和提交。 |
| 并发 | 一个 Store 拥有写锁和任务令牌。清空、撤销目录权限、变更排除词或补识别后，旧任务不得覆盖新状态。 |
| 更新 | 按消息 ID 更新补识别内容，重传复用已有识别，不移除未重新勾选的其他附件。单个坏文件可以独立失败。 |
| 日报 | 到期保存最近一期，保留 90 期。同日不重复生成。旧摘要冻结，发生补识别的回链提示查看最新简报。 |
| 数据 | 原目录 `.local/`、消息 ID、JSON 格式、语音模型和图片识别路径不变。个人资料为明文，适合可信本机用户。 |

## 接口与扩展

GET 提供 `/api/state`、`/api/model-status`、`/api/recognizers`。POST 提供 `/api/preview`、`/api/import`、`/api/prefs`、`/api/clear`、`/api/demo-event`、`/api/digest` 和 `/api/ai`。普通业务路径统一在 [src/http.py](../src/http.py) 注册，未知路径无默认操作。

新业务逻辑优先在独立的领域函数中验证。涉及读写时由 Store 协调，避免创建第二个写入者。独立测试使用临时数据目录。新增可见字段时同步核对浏览器数据投影和个人资料隔离。启动及测试见 [README](../README.md)。
