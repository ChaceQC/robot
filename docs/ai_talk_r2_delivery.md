# ai_talk 阶段 2 交付记录

- 日期：2026-10-08（Asia/Shanghai）。
- 范围：执行计划的阶段 2“提示词、图文上下文与 provider 适配”，对应 R04、R06、R07、R10。
- 状态：代码与受控验证完成。真实上游验证受配置阻塞：DS 最小文本请求返回 HTTP 401，Luna 缺少必要配置；真实图文、缓存及 QQ 使用验收仍待验证。
- 主计划：[ai_talk_execution_plan.md](ai_talk_execution_plan.md)。阶段 3–5 保留待实施状态。

## 1. 已交付行为

| 计划要求 | 实现位置 | 本阶段结果 |
| --- | --- | --- |
| 固定、版本化系统规则 | [settings/config.py](../plugins/ai_talk/settings/config.py)、[services/context.py](../plugins/ai_talk/services/context.py) | 系统规则版本为 `ai-talk-r2-v1`；删除重复格式禁令、80 字硬限制和工具关键词门槛；明确引用、图片、工具失败及真实身份边界 |
| 旧会话直接使用新规则 | [services/chat_client.py](../plugins/ai_talk/services/chat_client.py)、[sessions/state.py](../plugins/ai_talk/sessions/state.py) | 请求只注入一次当前规则；旧 system/developer 视为插件旧规则；成功提交时迁移规则，保留用户、助手和工具内容，不要求清空历史 |
| 动态内容稳定追加 | [messaging/inputs.py](../plugins/ai_talk/messaging/inputs.py) | 消息时间、来源、发言者与入口只在本轮 user 消息中构造一次；历史字符串不补写元信息；工具回合不刷新时间 |
| provider 绑定与隔离 | [settings/providers.py](../plugins/ai_talk/settings/providers.py)、[services/chat_client.py](../plugins/ai_talk/services/chat_client.py) | DS 改为读取 `DS_API_KEY`；预热与实际客户端使用同一档案；模型、超时、推理参数可分别配置；每轮固定档案 |
| 原生图文与后续追问 | [services/chat_client.py](../plugins/ai_talk/services/chat_client.py)、[services/context.py](../plugins/ai_talk/services/context.py) | 保留 R1 的受控图片引用、编号、访问范围与字节缓存；真实 `input_image` 与文字进入主模型；后续提问及工具回合继续携带图片，无独立识图调用 |
| 完整的流式结果判断 | [services/responses_stream.py](../plugins/ai_talk/services/responses_stream.py) | 区分完成、失败、截断、取消、错误与连接中断；普通流结束不代表成功；空回答不结算成功 |
| 工具参数流校验 | [services/responses_stream.py](../plugins/ai_talk/services/responses_stream.py) | 支持交错参数增量、无 name 的参数 done 事件及最终快照；区分输出项 ID 与调用 ID；拒绝未收完整、缺 ID、重复 ID、无效 JSON、重复字段或非对象参数 |
| 用量记录与汇总 | [services/usage.py](../plugins/ai_talk/services/usage.py)、[features/ai_talk.py](../plugins/ai_talk/features/ai_talk.py) | 逐次记录状态、时间和实际 token 字段，在 `ai_runs.usage` 保存整轮汇总；失败、截断或取消时保留已经收到的用量 |
| 上下文选择 | [services/context.py](../plugins/ai_talk/services/context.py) | 后续按用户要求取消 token 预算裁剪；仅按图片数量选择旧图文轮次，保留工具调用/结果配对、纯文字历史、当前轮次及追问所需的最近图片轮次 |

R1 的 QQ 号会话主键、来源投递目标、停止/清空保护与历史读取接口继续使用。旧 system 规则仅在模型请求及成功提交的工作副本中迁移，加载数据库不会批量改写所有用户。独立 `#gpt` 服务未作本阶段改动。

## 2. provider 配置与验证限制

非敏感请求档案版本为 `responses-r2-v1`，工具定义版本为 `ai-talk-tools-r2-v1`。每次请求构造使用本轮固定的档案和固定工具顺序；不添加未经确认支持的缓存控制参数。

| 项目 | DS | Luna |
| --- | --- | --- |
| 凭据环境变量 | `DS_API_KEY`，不回退到其他 provider 的凭据 | `LUNA_KEY` |
| 上游地址 | 可选 `DS_BASE_URL`，未设置时沿用代码中原有上游 | 必需 `LUNA_URL` |
| 模型 | 可选 `DS_MODEL`，默认沿用原模型 | 可选 `LUNA_MODEL`，默认沿用原模型 |
| 请求超时 | `DS_TIMEOUT_SECONDS`，默认 30 秒 | `LUNA_TIMEOUT_SECONDS`，默认 30 秒 |
| 推理强度 | `DS_REASONING_EFFORT`，默认 `max` | `LUNA_REASONING_EFFORT`，默认 `max` |
| 特有请求字段 | 保留 `extra_body.user_id` | 保留 `store=false`，不携带 DS 的扩展字段 |

超时接受 1–600 秒的有限数值。推理强度允许 `none/minimal/low/medium/high/xhigh/max`，`off` 表示省略该参数；所选值是否被当前上游接受仍取决于该上游。地址不能内嵌账号、密码或查询鉴权参数。SDK 自动重试保持为 0。

凭据只在初始化对应客户端时从环境变量读取，不进入请求上下文、日志或交付记录。代码没有修改运行环境中的密钥、地址或 `config.ini`。

本轮真实检查仅使用无私人内容的最小文本问题，并限定输出、不执行工具：

| provider | 实际结果 | 可得结论与后续动作 |
| --- | --- | --- |
| DS | 一次请求返回 HTTP 401，约 0.895 秒；未提供 usage | 当前凭据与沿用上游的鉴权未通过。需管理员核对该上游对应的 `DS_API_KEY` 与 `DS_BASE_URL`；没有继续请求图片或自动改用其他凭据/上游 |
| Luna | `LUNA_KEY`、`LUNA_URL` 均未配置，未发起请求 | 配置到位后补充真实文字、原生图文与连续追问验证 |

`image_input_providers` 继续沿用 R1 的能力开关，默认空列表。本轮没有启用实际运行设置。受控输入证明请求中确实携带图像；HTTP 401 与缺少配置不能证明主模型具备或不具备视觉能力，因此真实图文与缓存支持仍标记待验证。

## 3. 上下文选择与历史保留

后续按用户要求取消本地 token 限制：不再按估算 token 数裁剪上下文，也不因剩余 token 不足停止工具。旧设置 `context_budget_tokens` 和 `context_output_reserve_tokens` 在读取及合并保存时忽略，历史中的 `_context_start_turn` 标记不再缩小请求范围，新回复不再写入该标记。设置仍存储在 SQLite `kv_store` 的 `ai_talk_settings/global`，保留以下估算字段：

| 字段 | 默认值 | 允许范围 | 含义 |
| --- | --- | --- | --- |
| `context_image_tokens` | 1600 | 256–32768 | 仅用于每个图片块的 token 估算统计，不限制请求，也不是上游图片计费 token |

文本按 UTF-8 字节数除以 3 向上取整，再计入消息开销、系统规则、工具定义和图片估算值。这些数值只用于观测，不参与是否允许请求或执行工具的判断；实际用量另外取自上游。主对话不主动设置输出 token 上限，模型实际窗口由上游决定。

仅当图片数超过 `max_images` 时，按完整 user 轮次移除较早的图文内容；不会为了该数量限制移除不含图片的纯文字轮次。没有超出图片数量时，完整历史都进入请求，不再沿用旧 token 窗口。

没有新图片的追问会保留最近一个图文轮次，图片仍通过受控 `image_ref` 解析真实图像内容。当前轮次及必须保留的图片超过数量上限时，明确报告实际张数与 `max_images`，不会称为 token 或剩余上下文不足。已经确认生成的图片仍保留并按原规则投递。

图片数量筛选不会删除原有完整用户历史、引用或图片记录；省略的是本次发送给模型的旧图文轮次。请求中带有图片范围说明，避免模型编造未提供的早期内容。明确引用更早的真实消息可重新引入对应图片；不能把内部 ID 或本地路径当作图片内容发给模型。

更新部分全局设置时，应合并原有值，避免替换其他开关。例如以下示例仅用于说明，本轮未执行：

```python
from plugins.ai_talk.settings.runtime import save_settings

current = storage.get_value("ai_talk_settings", "global", {})
save_settings(storage, {
    **current,
    "context_image_tokens": 1600,
})
```

## 4. 用量口径与存储升级

`ai_runs` 增加 `usage TEXT NOT NULL DEFAULT '{}'`。新库直接建列；已有 R1 库通过检查列后执行一次 `ALTER TABLE` 补列，可重复初始化。`ai_sessions` 主键、表结构与读取路径不变。实际运行数据库尚未迁移，需重启加载代码及增量结构。

`usage.calls` 逐次保存以下内容：

- `input_tokens`、`output_tokens`、`cached_input_tokens`、`cache_write_tokens`：仅使用实际返回的非负整数；未提供为 `null`。
- `status`、`finish_reason`、脱敏错误码、首段正文耗时、总耗时与事件数。
- 估算的输入量、实际组装图片数、省略轮次数和本次是否移动窗口。这些预算指标与上游 usage 分开。

整轮汇总规则：

- 某字段每次调用均有值时，顶层该字段才给出完整总量；只收到部分值时为 `null`，另用 `known_字段名` 和 `字段名_provided_calls` 表示已知小计和覆盖次数。
- 缓存命中比例为同时具有输入与缓存读取字段的调用的 `sum(cached_input_tokens) / sum(input_tokens)`。分母为 0 时不计算比例。
- 同时记录 `cache_covered_calls`、`cache_covered_input_tokens`、`cache_coverage`；不会用调用命中率的简单平均替代加权比例。
- 缓存写入缺失继续为未知，不把缓存未命中 token 当作缓存写入量，也不补零。
- 取消后仅允许把已接收统计写回原 run；这不会恢复其运行状态、扣次或写回已清空的会话。

当前真实探测没有取得 usage；文档中的有效统计场景来自受控返回，不代表当前上游实际缓存命中。

## 5. 聚焦验证

首次 44 项相关检查通过（约 3.025 秒）。补充“截断输出项后继续采集终止状态与 usage”场景后，复核阶段 2 的 20 项检查及 R1 的流取消检查，共 21 项通过（约 0.511 秒）。两次合计覆盖 45 个不同测试，不包含全仓测试。

| 计划场景 | 本轮证据 |
| --- | --- |
| A07 | 多条旧 system 规则替换为一个当前版本；旧字符串、结构化消息与历史查看链路保留 |
| A08 | 本轮/引用图片直接组装为 `input_image`；工具回合与跨模型追问继续携带同一图片字节；未配置能力时明确拒绝 |
| A15 | 完成/失败/截断/错误/取消/断流、空输出、缺调用 ID、JSON 截断和非对象参数均有受控覆盖；失败不执行工具、不提交历史或扣次，后续提问可继续 |
| A16 | 连续请求和工具回合前缀相等；元信息时间固定；多调用 usage 加权汇总；缺失字段、0 与未知分别处理 |
| A18（本阶段部分） | 按 token 估算和图片数移动完整轮次窗口；保留图片与工具配对；无法容纳当前输入时明确终止 |
| R1 兼容 | QQ 隔离、触发优先级、引用归属、停止/清空、图片缓存、投递失败及原有失败收尾回归通过 |
| 存储 | 旧 R1 `ai_runs` 补列后结果不丢失；重复初始化成功；未知用量以 `null` 往返 SQLite |

实际执行的聚焦命令：

```powershell
uv run --no-project --python 3.13 --with msgspec --with openai --with requests --with ddgs --with pillow python -X utf8 -B -m unittest tests.test_ai_talk_r2 tests.test_ai_talk_foundation tests.test_plugin_regressions.PluginRegressionTests.test_ai_failed_answer_and_failed_error_notice_release_user

uv run --no-project --python 3.13 --with msgspec --with openai --with requests --with ddgs --with pillow python -X utf8 -B -m unittest tests.test_ai_talk_r2 tests.test_ai_talk_foundation.StreamCancellationTests
```

测试使用临时 SQLite、内存图片与模拟模型/QQ 发送端；另有上述一次真实 DS 文本请求。未启动机器人、进行 QQ 投递或调用图片生成服务。项目 Python 版本、依赖清单与锁文件未改动。

另对 14 个修改或新增的 Python 文件完成 AST 语法、UTF-8 严格解码及行尾空白检查，对主计划、交付记录与根目录进度文件完成 UTF-8 校对；交付记录中的本地文件链接均有效。检查未发现问题。

## 6. 后续验收

阶段 2 的真实图文与缓存验收项继续保留未勾选状态。配置修正后，应先确认文字请求可完成，再使用少量多图和连续追问样例记录真实 usage。阶段 3 的完整工具注册表、参数 schema 校验、执行预算和恢复检查点，以及阶段 4 的图片生成/编辑与复用仍按主计划实施。

协议实现参考本轮实际读取的 [OpenAI Responses 流事件](https://developers.openai.com/api/reference/resources/responses/streaming-events)、[函数调用](https://developers.openai.com/api/docs/guides/function-calling)及[提示词缓存](https://developers.openai.com/api/docs/guides/prompt-caching)文档。这些文档用于确定适配与统计方式，不作为当前自定义上游支持能力的实测证明。
