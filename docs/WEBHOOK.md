# WhatsApp Business 授权群接收说明

2026 年 12 月 23 日 · V0.2 本机试用

## 可以体验的功能

在演示空间打开今天的每日简报，点击「模拟收件」。两组虚构群消息经本地解析、授权过滤和去重，一共新增 3 条，另有 1 条私聊被忽略。点击「查看新议题」核对群名、原文与时间。点击「重放验证」可见重复 3 条、新增 0 条。「重置演示」仅移除本次模拟的消息。模拟按钮使用固定样例，不需要账号凭据，也不向外部发送请求。

本机的真实事件处理器默认关闭。本轮通过本机 HTTP 和合成签名事件验证处理逻辑，尚未接收真实企业账号的投递。个人已有 WhatsApp 群仍使用授权的聊天导出。企业群的创建、邀请和接收须具备相应的平台能力，参见 [WhatsApp Business Platform](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview) 和 [360dialog 群组说明](https://docs.360dialog.com/docs/messaging/groups)。

## 服务端配置

启动时从进程环境读取下列值，界面中不填写凭据。请通过可信的密钥管理方式向进程提供私密值，不将凭据写入仓库、启动脚本、前端、日志或截图。

| 环境变量 | 含义与本版校验 |
| --- | --- |
| CHATRADAR_WA_APP_SECRET | Meta 应用的 App Secret，用于验证请求签名。 |
| CHATRADAR_WA_VERIFY_TOKEN | 独立的回调验证令牌。它和 App Secret 必须不同，各 16 至 512 个可见字符。 |
| CHATRADAR_WA_WABA_ID | 允许的 WhatsApp Business Account ID，数字字符串，最多 48 位。 |
| CHATRADAR_WA_PHONE_NUMBER_ID | 绑定号码的 ID，最多 48 位数字。请使用 ID 字段，不能填展示电话号码。 |
| CHATRADAR_WA_GROUPS | 授权群 ID 到展示别名的 JSON 对象，例如 `{"sample-group-a":"演示小组甲","sample-group-b":"演示小组乙"}`。支持 1 到 100 个群。键不可重复，别名限 80 字且须唯一。 |

环境不完整或取值无效时，接收端不会启用。配置后需在「我的空间 → 偏好设置」确认有权处理这些群的消息，再开启接收并保存。旧版资料默认不接收。更换企业、号码、群清单或别名后，新的授权范围需再次启用。暂停会保留已收记录，清空我的空间会同时关闭接收并清除历史及去重记录。重新开启后再次投递的旧事件可能被视为新增。暂停、离线或平台未投递的历史无法自动补齐。

## 请求处理

此版本的 HTTP 服务仅监听 127.0.0.1。没有公网端点或隧道，Meta 无法从外部直接访问本机。若后续单独批准上线，需另行准备可信 HTTPS 服务，仅允许精确回调路径，保留原始请求字节和签名，禁止公开整个本机 Web 服务、数据或管理 API。本机现有 Host 仅允许绑定端口的 127.0.0.1 或 localhost。生产接入还需单独验证授权、加密存储、容量、限流和平台实际投递。

- GET `/webhooks/whatsapp` 校验唯一的 `hub.mode=subscribe`、`hub.verify_token` 和数字 `hub.challenge`，成功返回原样纯文本 challenge。POST 只接受 `application/json` 和唯一的 Content-Length，最大 1 MiB。用 App Secret 对原始字节计算 HMAC-SHA256，恒定时间对比唯一的 `X-Hub-Signature-256` 头，再解析 JSON。依据 [Meta Webhooks 验证说明](https://developers.facebook.com/docs/graph-api/webhooks/getting-started/) 与 [WhatsApp 接收端说明](https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/create-webhook-endpoint)。
- 接收对象为 `whatsapp_business_account`。逐一检查 `entry[].id`、`changes[].field=messages`、`value.messaging_product=whatsapp` 和 `value.metadata.phone_number_id`。只有 `value.messages[]` 中精确匹配 `group_id` 且具有有效 `id`、`from`、Unix 秒时间戳和 `type=text` 的 `text.body` 才会进入个人空间。单条正文上限 16,384 个字符。忽略私聊、群名单外消息、未支持的媒体等。消息结构参考 [Meta 群消息文档](https://developers.facebook.com/documentation/business-messaging/whatsapp/groups/groups-messaging) 和 [360dialog 群消息回调示例](https://docs.360dialog.com/docs/messaging/groups/messaging-api)。
- 收件按消息发送时刻转为电脑本地时间，迟到的事件进入对应的历史日期。已发站内日报快照保持不变，查看当日简报可见补录内容。重复消息按企业、号码及消息 ID 计算稳定标识，使用同一进程内的写锁和文件原子替换。只启动一个使用该数据目录的进程。重复投递不会更新最后新增时间。TXT 导出不含同一个平台 ID，两个渠道之间不保证去重。
- 成功投递的响应示例为 `{"added":3,"duplicates":0,"ignored":1}`。授权范围外或不支持的消息不入库，已验签批次仍返回 200。未配置返回 404，暂停或校验失败返回 403，格式错误返回 400，超大请求返回 413。写入失败或空间超过 10 万条上限时返回 500，未确认的批次可在排除原因后重试。认证请求和消息正文均不写访问日志。
- 应用将群别名、接收来源、文字、发送时间和群内成员代号保存在本机。成员代号根据授权企业、号码、群及发送者标识生成，同一人跨群显示不同代号。App Secret 轮换也可能改变代号。不会把发送者号码或资料名称作为元数据保存，正文自身仍可能包含敏感信息。本地存储为明文，建议限定在本人可信电脑使用。

## 独立测试

在 chatradar 目录执行 `python3 -B -m unittest discover -s tests -p test_webhook.py -v`。测试创建临时目录与随机回环端口，使用虚构消息，不读取真实企业配置或个人空间。覆盖验签、重放、并发、写入失败、旧状态兼容、停收、清空、隔离和进度页。摘要路由使用测试替身，模型实测另计。
