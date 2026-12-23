# ChatRadar 架构设计 · v0.1

2026 年 12 月 21 日 · 单机单用户 · 开发基线

浏览器只和同源 127.0.0.1 服务通信。前端使用静态 HTML、CSS、原生 JS 和本地 SVG。后端使用 Python 3.9+ 标准库，无包安装、外部 CDN、密钥或数据库迁移。独立于已有 radar/。专用本地目录中的 JSON 明文仅适用于本人可信电脑，系统用户是信任边界，不用于共享主机和公网。

    导出文件 / 专用收件目录 → importer.py → server.py 去重和原子保存
    demo.py 虚构样例 → 隔离的演示状态  ↗         ↓
    浏览器 ← /api/state 与用户操作 ← 服务端 → engine.py 按自然日聚类和提取证据
            → 可选 /api/ai → 本机模型适配器，仅处理手动选取的一组证据
    本机定时器 → 生成昨日简报 → 站内收件 → 用户主动查看

## 模块和接口约定

- server.py 负责 127.0.0.1:8765、静态白名单、同源校验、写请求、单写锁、状态和定时器。--data-dir 和 --port 可隔离验收。运行目录 .local/ 下独立 demo.json、personal.json 和 inbox/，忽略版本管理。重入锁内事务，临时文件同目录原子替换，权限限制为本机用户，拒绝超大请求。无数据外发。请求头 X-ChatRadar: 1 用于所有 API，验证 Host、Origin，不开放跨域。JSON 错误返回 {"error":"说明"}。
- 每条消息为 {id,group,at,sender,text}，时间为本机 ISO YYYY-MM-DDTHH:MM:SS，无时区文本按导出表面时间处理。稳定 ID 包含群名、时间、发言人、正文及完全相同记录出现次序。demo.messages(today) 返回此结构的列表，today 为 date。
- importer.parse_file(name, raw, group="", order="auto") 只读取限制体积的文本，ZIP 不解压到磁盘。返回 {messages,skipped,warnings}，失败 ValueError。order 可 auto/mdy/dmy。可选 ai.summarize(messages) 只访问本机回环模型，默认关，异常时回退到规则。
- engine.build(messages, day, prefs) 返回 {topics,tasks,groups,hourly,count}，只分析指定日期和之前记录。day 为日期字符串。prefs 包含 keywords、exclude、following、done 四个字符串数组。topics 元素为 {id,title,summary,kind,groups,ids,hits,history,unique}，kind 为 news/opportunity/update/action，history 为 [{date,ids,summary}] 含当天，ids 只指向证据；tasks 元素为 {id,text,group,at}，id 为消息 ID；groups 为 [{name,count,summary}]；hourly 为 24 个整数。相同正文压缩为一个观点，保留多源证据。关键词确定性匹配，规则摘要可能遗漏或误归类，避免无依据推断。
- GET /api/state?space=demo|personal&date=YYYY-MM-DD 返回 {space,today,date,dates,messages,brief,prefs,lastImport,reports,inbox,aiEnabled}。messages 不超过选定日期，dates 为全部有资料的日期，省略 date 默认最新有数据日。brief 为 build 的结果。prefs 另有 time (HH:MM)、schedule 和 watch 布尔值。reports 为 [{date,created,count,topics}]，topics 为标题数组。inbox 为最近逐文件导入结果列表。仅在本机使用。对大量记录的扩展方向为按来源分页和增量索引。
- POST /api/import {space:"personal",files:[{name,data,group,order}]}，data 是 Base64，返回 {results:[{name,added,duplicates,skipped,warnings,error}],date}。POST /api/prefs {space,patch} 部分更新。POST /api/clear {space:"personal",confirm:true} 重置个人空间。POST /api/ai {space,ids} 对指定证据请求可选本机摘要，返回 {summary}。更新后重新 GET。控制写入范围，所有用户文本以文本呈现。
- 监视专属收件目录默认关闭。只接收稳定的普通文件，忽略符号链接。轮询限频，文件错误单独反馈。不改源文件。站内日报由运行中的服务按电脑本地时间生成，首次启动或休眠后补最近到期日，重复运行幂等。报告记录当时摘要，点开日期查看可随补录变化的最新证据。无常驻系统任务和邮件发送。

## 验证和回退

开发各自使用临时目录、模拟数据和端口。解析器、规则、接口、调度、权限和完整用户路径分别回归。交由非作者评审。关闭本机进程即可停用，不影响其他产品。推荐将敏感记录存于磁盘加密的个人账户内，使用完毕清空个人空间并自行处理原始导出、收件目录与已下载的简报。未来有多人或远程访问需求时应另设计认证、隔离、加密、授权与审计。

## 实现补充

- brief.dormant 是关注或曾匹配兴趣词、所选日期没有记录的议题，按最近活动排序。当前 topics 的 hits 同样覆盖该议题此前的讨论。全量原文、每小时消息数保留被关键词排除的部分，过滤作用于自动选择的内容。
- reports 保留 90 期，extracts 对应前 10 个标题的摘录，reportDates 只返回日期便于检测新一期。浏览器通知由用户手动开启，只在页面存续时工作，通知不含聊天内容。
- API 本机单进程运行。默认拒绝外站写入、跨域响应和静态资源目录外的读取。自定义请求头只用于挡住普通跨站页面，不能替代操作系统用户隔离。轮询条件与删除影响见 README。
