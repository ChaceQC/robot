# ai_talk R0–R1 交付记录

- 日期：2026-10-08（Asia/Shanghai）。
- 范围：R0 基线准备，以及执行计划的阶段 1“会话、输入与触发基础”。
- 状态：代码、增量表结构和受控验证完成；真实上游、QQ 投递与用户验收待后续阶段。
- 主计划：[ai_talk_execution_plan.md](ai_talk_execution_plan.md)。

## 1. R0 基线

当前目录没有 Git 元数据。本轮保存了 30 个原有源码/文档文件及 SHA-256 清单，位置为 [R0 基线清单](../output/ai_talk_r0_baseline_20261008/BASELINE.md)。未复制 config.ini、环境变量、数据库或私人图片。

原有命令索引 4 项和 AI 失败收尾 1 项回归通过。当前系统 Python 3.13 解释器没有本阶段所需第三方库，验证改用 uv 的临时依赖环境；项目 Python 版本、pyproject.toml 和 uv.lock 未修改。

## 2. R1 交付与代码对应

| 计划交付 | 实现位置 | 已完成行为 |
| --- | --- | --- |
| QQ 号会话与单用户保存 | [sessions/state.py](../plugins/ai_talk/sessions/state.py) | 保留 ai_sessions.user_id 与旧加载格式；每次只保存受影响用户；加锁管理各用户的当前请求 |
| 结构化路由 | [commands/models.py](../robot_core/commands/models.py)、[matchers.py](../robot_core/commands/matchers.py)、[router.py](../robot_core/commands/router.py) | 新增 CmdType.message；谓词接收完整 Message；保留原路由权限过滤与注册顺序 |
| 输入与触发 | [messaging/inputs.py](../plugins/ai_talk/messaging/inputs.py) | 前缀、@、引用按优先级归并；保留正文、图片、@、直接引用的顺序与来源；不再限制单消息段 |
| 运行与回复索引 | [repositories/ai_runtime.py](../robot_core/persistence/repositories/ai_runtime.py) | 来源事件唯一约束；记录模型结果和发送状态；仅实际返回消息 ID 的 AI 回复可自动续聊 |
| 图片缓存与访问范围 | [messaging/images.py](../plugins/ai_talk/messaging/images.py) | 按 QQ 号建立引用，内容校验后原子落盘；缓存过期可依真实来源重取；活动请求与待发送结果受清理保护 |
| 共享图片获取 | [gpt_image/services/image_inputs.py](../plugins/gpt_image/services/image_inputs.py) | 两个入口共用 Base64、HTTP、NapCat 图片获取及硬上限；原 #gpt 生成、额度、重试、发送函数与 R0 基线一致 |
| 原生图片块组装 | [services/chat_client.py](../plugins/ai_talk/services/chat_client.py) | 旧字符串历史仍可读取；把自己的 image_ref 解析为真实 input_image；工具回合与后续提问继续携带历史图片 |
| 控制命令与后台执行 | [features/ai_talk.py](../plugins/ai_talk/features/ai_talk.py)、[session_commands.py](../plugins/ai_talk/features/session_commands.py) | 模型请求离开事件处理线程；停止/清空立即使旧请求失效；历史支持图片说明；主人操作核对权限和目标 |
| 固定投递目标与长回复索引 | [messaging/sending.py](../plugins/ai_talk/messaging/sending.py) | 启动时冻结请求来源；普通回复和合并转发均取得消息 ID，不使用只有 bool 的转发结果登记引用 |

会话键始终只有实际发言者的 QQ 号。群号、私聊位置、机器人账号及消息 ID 只进入来源记录、去重键和投递目标。同一用户跨群、私聊、DS/Luna 切换时沿用历史。

引用他人的回复只取被引用消息的可见内容。合并转发引用可取已登记的那条已发送结果；不会加载对方会话。默认只展开直接引用，更深引用给出未展开说明。引用失败会保留本轮正文并标记内容缺失。

模型调用期间使用会话工作副本，只有当前有效请求可以提交完整历史。停止或清空之后，旧工作副本不能写回、继续发起工具或投递新结果。已经发出的网络请求仍受上游与网络超时约束，停止不代表远端操作已经撤销。

忙碌、额度不足、无效输入、图片错误和模型/工具异常不扣对话次数。模型完成后即保存历史并结算一次；最终投递失败可通过本人历史读取结果。本期尚未实现后续阶段的图片生成重发与完整执行检查点。

## 3. 非敏感设置

设置使用已有 SQLite kv_store，namespace 为 ai_talk_settings。global 保存全局设置；group:群号 保存该群的覆盖。私聊只使用全局设置。读取时只接受白名单字段与正确类型；非法值不会隐式开启功能。

| 字段 | 类型与默认值 | 范围与作用 |
| --- | --- | --- |
| prefix_enabled | bool，true | #ds / #luna 前缀聊天开关，可群级覆盖 |
| mention_enabled | bool，false | @机器人触发，可群级覆盖；@全体与@其他人不触发 |
| reply_enabled | bool，false | 引用已登记 AI 回复续聊，可群级覆盖 |
| reply_others_enabled | bool，false | 配合 reply_enabled 允许引用给他人的 AI 回复触发，可群级覆盖 |
| default_provider | str，ds | ds 或 luna；供 @ 和引用他人回复使用，可群级覆盖 |
| image_input_providers | list，[] | 经管理员确认支持原生图像输入的入口；可填写 ds、luna |
| max_images | int，4 | 1–16；本轮及历史发送给模型的图片数也受此上限约束 |
| max_image_bytes | int，10485760 | 1024–26214400；默认 10 MiB，最高不超过原 25 MiB |
| max_image_pixels | int，25000000 | 1–64000000；超限说明原因，当前阶段不静默降清晰度 |
| image_decode_seconds | number，5 | 0.1–30；在可终止子进程中验证及解码 |
| image_retention_days | int，7 | 图片物理缓存保留时间 |
| record_retention_days | int，30 | 运行记录保留时间；图片过期后的来源元数据继续保留此天数 |
| max_quote_chars | int，8000 | 直接引用文字总上限，超过时明确标记截断 |
| max_text_chars | int，20000 | 当前正文上限，超过时请用户拆分 |
| max_parts | int，128 | 消息段上限；引用超过上限明确标记 |
| max_quotes | int，4 | 单次引用消息数上限 |
| max_active_requests | int，4 | 基础后台请求上限；旧请求尚在等待网络返回时仍计入物理执行名额 |

设置 API 位于 [settings/runtime.py](../plugins/ai_talk/settings/runtime.py)。以下为管理员按需执行的示例，本轮没有写入实际运行设置。save_settings 替换对应层的设置；未填写字段继承全局或默认值。

~~~python
from robot_core.persistence.storage import get_storage
from plugins.ai_talk.settings.runtime import save_settings

storage = get_storage()
save_settings(storage, {
    "prefix_enabled": True,
    "mention_enabled": False,
    "reply_enabled": False,
    "default_provider": "ds",
})
save_settings(storage, {
    "mention_enabled": True,
    "reply_enabled": True,
    "reply_others_enabled": False,
    "default_provider": "ds",
}, group_id="替换为验收群号")
~~~

image_input_providers 默认空列表，因为本轮没有验证真实上游图像能力。图文请求遇到未配置的入口会明确提示，保留本人历史、不扣次数，也不会另行调用识图服务。只有确认对应上游能力后才应将其加入列表；开启设置本身不能替代真实验证。

设置不接收 API Key、带鉴权信息的地址或任何凭据。本轮没有改写现有模型与图片服务的凭据配置。

## 4. 使用方式

| 输入 | 行为 |
| --- | --- |
| #ds 问题 / #luna 问题 | 指定本轮入口，使用本人同一份历史 |
| 前缀 + @机器人 + 引用 + 图片 | 作为同一个有序输入，仅开始一个请求 |
| 引用本人 AI 回复继续提问 | reply_enabled 开启时沿用该回复的 provider |
| 引用给他人的 AI 回复 | 需 reply_enabled 与 reply_others_enabled 同时开启，使用默认 provider；只带入可见引用 |
| 引用普通聊天 + 前缀或已开启的 @ | 作为本轮资料；单独引用普通聊天不自动启动 AI |
| #gpt 等显式其他命令 + @机器人 | AI 泛化 @/引用入口让路 |
| #ds 停止 / #luna 停止 | 停止本人当前请求；也接受“停止回答”“停止对话” |
| #ds 清空对话记录 | 使本人旧请求失效并清空历史，普通用户保留已用次数 |
| #ds 查看历史对话 / 查看剩余轮次 | 查看本人历史或剩余额度；历史中图片有可读说明 |
| 主人：#ds 清空对话记录 QQ号 | 取消并清空指定用户，沿用主人清空时重置次数的行为 |
| 主人：#ds 重置对话次数 QQ号 | 重置指定 QQ 号额度，不破坏正在执行请求的收发状态 |
| 主人：#ds / #luna 添加群黑名单 群号（或移除群黑名单） | 管理对应 provider 的专属群黑名单 |

原访问权限对所有入口生效，普通对话统一检查选定 provider 的群黑名单。控制命令先于普通聊天；关闭前缀聊天后，带前缀的停止、清空和管理命令仍可使用。引用内容不会成为管理指令，也不会改变主人身份。

## 5. 数据与加载

增量建表沿用 SQLiteSchemaInitializer 的 CREATE TABLE / INDEX IF NOT EXISTS：

- ai_sessions 主键、字段与旧历史格式不变；不以清空数据库完成升级。
- ai_runs 新增来源唯一约束、QQ 号、provider、状态、已完成结果、消息 ID 和发送状态。启动时将尚在执行的旧记录标记 interrupted，不自动重放。
- ai_images 保存用户归属、真实消息来源、受控缓存相对路径、校验值、格式、尺寸、版本与过期时间。不同用户可以复用相同物理数据，但必须分别取得自己的引用。
- 图片实体位于 data/ai_talk/images/。下载大小有硬上限；只接收 PNG/JPEG/WebP 静态图片；不读取用户直接指定的本机路径。
- 清理由后续对话惰性触发，最多每小时执行一次。正在运行或已完成但待发送的关联图片不删除。失效引用保留足够的来源元数据用于重取，重取失败会请用户重新提供图片。

本轮验证只构造临时数据库和图片目录，没有启动机器人或迁移实际运行数据库。部署时需重启机器人加载新增的核心命令类型与表结构；仅重载 ai_talk 插件不足以替换已加载的核心模块。

## 6. 验证结果

最终聚焦回归：31 项通过，耗时约 2.9 秒。测试文件为 [test_ai_talk_foundation.py](../tests/test_ai_talk_foundation.py)、[test_command_router_index.py](../tests/test_command_router_index.py)，以及原 [test_plugin_regressions.py](../tests/test_plugin_regressions.py) 中的 AI 失败收尾场景。

| 计划场景 | 本轮受控证据 |
| --- | --- |
| A01、A02 | 同 QQ 号跨群/私聊/入口接续；两用户同时阻塞在模拟模型，历史和投递仍隔离 |
| A03、A17 | 默认与群覆盖开关；精确 @；已有权限、provider 黑名单；普通引用与其他插件命令不误触发 |
| A04 | 前缀+@+引用归并；执行中与完成后重复事件均不再执行或扣次 |
| A05、A06 | 引用他人只取可见结果，不额外加载会话；文字和两张实际 PNG 按顺序进入同一主模型请求 |
| A11 | 图片尺寸/体积/格式/解码超时约束；过期清理、活动/待发送保护及依原消息恢复 |
| A14 | 旧请求停止/清空后不能运行工具、写回或释放新请求的状态；新问题可继续 |
| A15（本阶段部分） | 流取消关闭连接；旧未完成工具回合整体恢复；interrupted 记录阻止事件重放 |
| A18（本阶段部分） | 基础后台名额、图片输入上限、模型失败、投递和错误提示都失败时仍释放当前用户 |
| R10 | 旧字符串历史、新图片说明、主人的目标检查、单用户保存、真实转发 planner 的消息 ID，以及 #gpt 共享图片输入 |

验证命令：

~~~powershell
uv run --no-project --python 3.13 --with msgspec --with openai --with requests --with ddgs --with pillow python -X utf8 -B -m unittest tests.test_ai_talk_foundation tests.test_command_router_index tests.test_plugin_regressions.PluginRegressionTests.test_ai_failed_answer_and_failed_error_notice_release_user
~~~

另已完成修改模块语法/隔离导入检查，33 个相关 Python 文件通过 UTF-8 严格解码与行尾空白检查。临时数据库和图片由测试自动清理。没有运行全仓测试或调用收费模型/生图服务。

## 7. 留给阶段 2–5 的事项

本轮只完成 R0–R1，后续仍按主计划推进：

- 阶段 2：版本化系统提示词、动态元信息与上下文预算、provider 绑定核对、完整终止事件/参数流和 usage。当前 DS 分支读取 LUNA_KEY、预热检查 DS_API_KEY 的既有不一致已登记；本轮未更换服务商或修改绑定。
- 阶段 2/5：实际 DS/Luna 主模型的图像输入能力、连续追问与缓存返回字段验证。
- 阶段 3：完整工具注册、参数校验、各层预算/重试协调、所有中断检查点与发送结果恢复。
- 阶段 4：把图片生成/编辑接入 AI 工具，与 #gpt 共用额度和生成互斥，完成生成结果去重与重发。
- 阶段 5：真实 NapCat 消息投递和用户验收。本轮的模拟成功不记为上述验收完成。
