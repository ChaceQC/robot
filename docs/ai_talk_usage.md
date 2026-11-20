# ai_talk 配置、使用与部署

适用版本：2026-10-08 的 R1—R5 交付。实际验收结果见 [阶段 5 交付记录](ai_talk_r5_delivery.md)，范围和验收标准见 [执行计划](ai_talk_execution_plan.md)。

## 1. 运行环境与加载

项目使用 uv、Python 3.13 和现有 `uv.lock`。在项目目录执行：

```powershell
uv sync --locked
uv run --no-sync robot-cli
```

进入 `robot>` 后使用 `bot start`、`bot status`、`bot stop`；`tui` 打开管理界面。本次交付没有改变 Python 版本或锁文件；完整依赖安装和实际启动需在机器人部署环境完成。

- `ai_talk` 声明 `ddgs`、`openai`、`requests`，与当前导入和查询链路一致。
- `gpt_image` 声明 `openai`、`requests`、`PIL`（安装包 `pillow`），覆盖生成、下载与生成图验证。
- 上述包均已在项目 `pyproject.toml` 和锁文件中声明。Pillow 保持为 AI 图片处理按需使用的依赖；缺少它时普通文字聊天仍可运行，图像处理会明确说明不可用。
- 核心命令路由、NapCat 一次发送接口和 SQLite 结构均有改动，部署时需要完整重启机器人，仅重载 `ai_talk` 插件不足以加载这些改动。

启动时增量创建 `ai_runs`、`ai_images`、`ai_image_operations`、`ai_image_uses`，并为旧 `ai_runs` 补齐 `usage`、`checkpoint`、`delivery`。保留 `ai_sessions.user_id` 主键与旧历史。迁移可重复执行；旧运行只恢复状态，不自动重放模型、生成或发送。

## 2. 凭据与 provider

聊天与图片服务通过机器人进程的环境变量读取配置。NapCat 继续使用原 `config.ini` 的 `[Bot]` 字段，支持 `ROBOT_BOT_*` / `ROBOT_*` 环境覆盖。凭据不放入 SQLite 的 AI 设置、提示词或日志；修改部署进程环境后重启进程使其生效。

| 字段 | 类型、默认值与用途 |
| --- | --- |
| `DS_API_KEY` | DS 凭据，必需；不回退使用 Luna 或图片服务的凭据 |
| `DS_BASE_URL` | DS 地址，可选；省略时沿用现有代码中的上游 |
| `DS_MODEL` | 字符串，默认 `deepseek-v4.1-flash` |
| `DS_TIMEOUT_SECONDS` | 数值，默认 30，范围 1–600 秒 |
| `DS_REASONING_EFFORT` | 字符串，默认 `max` |
| `LUNA_KEY` / `LUNA_URL` | Luna 凭据与地址，均必需 |
| `LUNA_MODEL` | 字符串，默认 `gpt-5.6-luna` |
| `LUNA_TIMEOUT_SECONDS` | 数值，默认 30，范围 1–600 秒 |
| `LUNA_REASONING_EFFORT` | 字符串，默认 `max` |
| `GPT_IMAGE_API_KEY` / `GPT_IMAGE_BASE_URL` | 图片服务凭据与地址，均必需；AI 工具和独立 `#gpt` 共用 |
| `GPT_IMAGE_MODEL` | 字符串，默认 `gpt-image-2.5` |
| `GPT_IMAGE_MAX_PER_USER` | 正整数，默认 30；成功生成次数上限，与原 `gpt_image` 计数共用 |

聊天推理强度接受 `none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`；`off` 表示省略参数。实际可接受值依赖配置的上游。Luna 保留 `store=false`，不携带 DS 的扩展字段。聊天上游地址不允许内嵌用户名、密码或查询鉴权参数。

不要通过模型名称推断图像输入或缓存能力。主模型图文、图片生成服务、NapCat 投递分别验证；主模型文字成功不能代替另外两项。

## 3. 非敏感设置

设置存放在 SQLite `kv_store`，namespace 为 `ai_talk_settings`。`global` 保存全局字段，`group:群号` 保存群覆盖；私聊使用全局值。只有前五个触发字段支持群覆盖，其余都是全局字段。

| 字段 | 类型 | 默认 | 范围或作用 |
| --- | --- | --- | --- |
| `prefix_enabled` | bool | `true` | 前缀普通对话开关；控制命令仍可使用 |
| `mention_enabled` | bool | `false` | @机器人触发 |
| `reply_enabled` | bool | `false` | 引用已登记 AI 回复触发 |
| `reply_others_enabled` | bool | `false` | 配合上一项，允许引用给他人的 AI 回复触发 |
| `default_provider` | str | `ds` | `ds` / `luna`；用于 @ 和引用他人回复 |
| `image_input_providers` | list | `[]` | 经确认可直接读取图片的聊天入口，元素为 `ds` / `luna` |
| `max_images` | int | `4` | 1–16；当前输入和相关历史图片合计上限 |
| `max_image_bytes` | int | `10485760` | 1024–26214400 字节，即默认 10 MiB、最多 25 MiB |
| `max_image_pixels` | int | `25000000` | 1–64000000 像素 |
| `image_decode_seconds` | number | `5` | 0.1–30 秒，图片解码上限 |
| `image_retention_days` | int | `7` | 1–365 天，图片缓存保留期 |
| `record_retention_days` | int | `30` | 1–365 天，运行及图片来源记录保留期 |
| `max_quote_chars` | int | `8000` | 100–32000，引用文字上限 |
| `max_text_chars` | int | `20000` | 100–64000，当前正文上限 |
| `max_parts` | int | `128` | 1–512，有序消息段上限 |
| `max_quotes` | int | `4` | 1–8，直接引用数上限 |
| `max_active_requests` | int | `4` | 1–32，全局活动对话上限；同 QQ 号另有互斥 |
| `context_image_tokens` | int | `1600` | 256–32768，仅用于每图 token 估算统计，不限制请求，也不是上游计费 token |
| `max_model_calls` | int | `12` | 2–30，包含最终整理 |
| `max_tool_calls` | int | `24` | 1–64，工具实际尝试次数，重试也占用 |
| `max_tool_repeats` | int | `2` | 1–4，同参数重复上限 |
| `max_tool_attempts` | int | `2` | 1–3，只读工具最大尝试次数，含首次 |
| `max_tool_result_chars` | int | `8000` | 1024–16000，单次工具结果的字符上限；长结果提供继续读取引用 |
| `max_run_seconds` | number | `180` | 1–900 秒，输入、模型和工具的总时限 |
| `final_response_reserve_seconds` | number | `20` | 0.1–120 秒，实际最多占总时限一半 |
| `delivery_timeout_seconds` | number | `10` | 1–30 秒，最终投递等待时限 |
| `image_generation_enabled` | bool | `false` | AI 内生成/编辑开关，不控制独立 `#gpt` |
| `max_active_image_generations` | int | `2` | 1–8，两个生图入口共用的在途上限 |
| `image_generation_timeout_seconds` | number | `300` | 1–300 秒；AI 内还受本轮剩余预算限制 |

本插件不再设置本地上下文 token 上限、输出 token 预留或工具执行前的剩余 token 门槛，也不按 token 估算裁剪历史。旧配置中的 `context_budget_tokens`、`context_output_reserve_tokens` 在读取及合并保存时忽略，历史中的旧 token 窗口标记也不再影响请求；无需清空会话或修改数据库。主对话请求不主动设置 `max_output_tokens`，实际模型窗口由上游决定。图片数量仍由 `max_images` 单独控制，超限时报告具体张数和上限。

需要一次开启 @、引用本人/他人的 AI 回复、DS/Luna 看图及对话内生成/编辑时，可在 Windows 部署环境运行：

```powershell
uv run --no-project --python 3.13 python -X utf8 -B scripts/enable_ai_talk_features.py
```

[开启脚本](../scripts/enable_ai_talk_features.py) 保留其他设置，同步已有群级触发开关，并将配置正确写入 `ai_talk_settings/global`。图片服务配置优先复用当前进程或 Windows 用户环境；缺少地址和 Key 时交互输入，Key 隐藏输入，默认图片模型为 `gpt-image-2.5`。配置保存到 Windows 当前用户环境变量，不写入 SQLite 或脚本。完成后完整退出机器人及原终端，重新打开 PowerShell 再启动机器人，使新环境生效。脚本会通过现有存储入口初始化数据库结构，不启动机器人或请求上游；启用图片输入仍需对应聊天上游实际支持图片。

需要单独调整时，通过 [runtime.py](../plugins/ai_talk/settings/runtime.py) 的 `save_settings` 保存。该接口替换对应层的字段集合，更新时要合并已有值。以下为管理员在部署环境按需执行的示例，不是本次已应用的运行设置：

```python
from robot_core.persistence.storage import get_storage
from plugins.ai_talk.settings.runtime import save_settings

storage = get_storage()
group_id = "替换为指定验收群号"
current = storage.get_value("ai_talk_settings", f"group:{group_id}", {})
save_settings(storage, {
    **current,
    "mention_enabled": True,
    "reply_enabled": True,
    "reply_others_enabled": False,
    "default_provider": "ds",
}, group_id=group_id)
```

在隔离的验收环境，可先将候选入口加入全局 `image_input_providers`，完成第 6 节的真实图文场景，再根据结果决定部署环境的能力开关；开启列表本身不证明模型支持看图。生成服务就绪后按需开启 `image_generation_enabled`。开启时，系统提示会向模型说明 `generate_image` 和 `edit_image` 的用途。关闭时，对话模型收不到这两个工具；独立 `#gpt` / `#gptgif` 仍按生图服务配置工作。看图与生成各自独立：文字生图可用时，当前主模型可能仍无法看图。全局更新同样先读取并合并 `global` 原值，避免覆盖其他预算和开关。

## 4. 常用命令

| 输入 | 行为 |
| --- | --- |
| `#ds 问题` / `#luna 问题` | 选择本轮模型，沿用当前 QQ 号历史；前缀后留空格 |
| `@机器人 问题` | `mention_enabled` 开启时使用默认模型；@其他人或全体不触发 |
| 引用本人 AI 回复继续提问 | `reply_enabled` 开启时沿用该回复模型 |
| 引用他人的消息 + 前缀或 @ | 只引入可见材料，仍使用自己的会话；单独引用普通聊天不触发 |
| 提供两张图，`#ds 比较第一张和第二张` | 在主模型请求中直接携带图片，保留编号和顺序 |
| `#ds 刚才第一张图的文字是什么意思` | 保留相关历史图片，无独立识图请求 |
| `#ds 画一只蓝色小鸟` | AI 内生图开启时通过共享图片服务生成 |
| 引用图片，`#ds 将第一张改成水彩风格` | 由具备图像输入能力的主模型选择本人可访问的源图编辑 |
| `#gpt 画一只蓝色小鸟` | 独立生图，每条新命令重新生成，沿用原成功次数 |
| 本条附上静态图片（图片可在文字前后）、引用单图/多图，或同时提供两者，`#gpt 美化` | 每条新命令重新编辑全部源图，合计 1–16 张 PNG/JPEG/WebP，每张最多 25 MiB |
| 本条附上静态图片、引用单图/多图，或同时提供两者，`#gptgif 美化` | 使用全部源图和提示词生成 GIF，图片要求同上 |
| `#gpt 重发` / `#gpt 重发图片` | 重发本人已保存的生成结果，不重新生成或计次 |
| `#ds 重发图片` / `#luna 重发图片` | 同上，不请求聊天模型 |
| `#gpt 重新生成 完整提示词` / `#gpt 再生成 完整提示词` | 明确创建新生成操作；编辑仍需提供源图片 |
| `#ds 停止` / `#luna 停止` | 停止本人当前轮次；也接受“停止回答”“停止对话” |
| `#ds 清空对话记录` | 取消本人旧请求、清空本人历史；普通用户已用次数保留 |
| `#ds 查看历史对话` | 私聊查看本人发言和回复的正文；在群里只提示「请私聊机器人查看对话历史」 |
| `#ds 查看剩余轮次` | 查询本人的剩余额度；主人显示「不限」 |
| 主人：`#ds 清空对话记录 QQ号` | 清空指定用户，并沿用主人清空时重置次数的行为 |
| 主人：`#ds 重置对话次数 QQ号` | 重置指定 QQ 号的对话次数 |
| 主人：`#ds 添加群黑名单 群号` / `#ds 移除群黑名单 群号` | 管理 DS 专属群黑名单；`#luna` 管理 Luna 黑名单 |

同一个 QQ 号跨群、私聊和模型入口使用同一份历史。每轮回复发往发起该轮的位置；别处的新请求不能修改旧请求目标。不同 QQ 号的历史、图片权限、额度与执行状态分别管理。

`ai_sessions.cnt` 是已用轮次。机器人运行时通过 TUI 或 SQLite 修改并提交后，下次查询剩余轮次或发起新对话时会读取新值。已经开始的对话继续运行，成功后在数据库当时的值上加 1。

本条附图和主动引用的图片需要当前入口支持看图，并通过图片大小和权限检查。自动带入的历史图仍可用于追问；切到不能看图的入口、或旧图过期无法恢复时，模型继续收到历史文字和一条图片不可用的说明。关闭看图的入口不会下载历史图，已保存的历史也不会因此改变。

前缀、@、引用组合只启动一次。同一事件重复到达不重复结算。`#gpt` 等明确其他插件命令会让 AI 的泛化 @/引用触发让路；独立 `#gpt` 回复不是 AI 自动引用触发对象，可通过“引用 + #ds / #luna”继续对话。

独立 `#gpt` 和 `#gptgif` 同时有引用图片和本条附图时，会合并两者：引用图片在前，本条附图在后，各自保持消息内顺序。独立 `#gpt` 即使使用相同提示词和源图，新命令也会重新生成或编辑，成功后计次；取回已有结果可使用 `#gpt 重发` 或 `#gpt 重发图片`。AI 对话内生图仍保留原有的结果复用机制。

## 5. 结果、用量和恢复

模型会收到发言者的 QQ 昵称。系统提示要求用纯文本回答，发送回复或查看历史里的助手回答时也会转换 Markdown：去掉加粗等标记，表格按行展示，保留链接网址和代码内容。

每轮对话从开始执行起计时，15 秒内完成时没有等待提示；超过 15 秒仍在处理，QQ 只发一次「还在处理，完成后会回复」。模型、工具和重试共用这一个起点。停止、清空或结束后不再启动等待提示，等待提示不能用于引用续聊。

终端记录每次模型请求的 `tool_choice` 和 `tools`（工具名称），以及模型等待和工具尝试的耗时、状态和错误类型；`ai_runs.checkpoint.calls` 保存工具总耗时及各次尝试的 `elapsed_seconds`，不输出查询参数、网页正文或凭据。当前 `web_search` 使用 DDGS 的 Bing 后端，每次尝试上限 15 秒，默认最多尝试 2 次；前后还包含模型处理，因此整轮耗时可能明显超过一次搜索。

`ai_runs.status` 是执行状态，`checkpoint.result_status` 是结果状态，`send_status` / `delivery` 是 QQ 投递状态。模型回答已完成但发送失败时，仍保留生成结果；不能仅凭模型成功判定 QQ 已收到。

- 投递状态：`sent` 需实际消息 ID；明确拒绝为 `failed`；超时、断连、缺回执为 `unknown`；发送前停止为 `skipped`。晚到的真实回执会更新原投递，投递未知不会自动重发。图片可由本人明确重发，旧回执不会覆盖新一次重发的状态。
- 图片操作状态与投递分开。图片确认生成并保存后成功计次；发送失败不返还已经产生的生成次数，也不再次调用上游。上游结果未知时不自动重试。
- 停止或清空后，旧模型结果不能回写历史。尚在等待的图片生成可在迟到成功后保存独立结果和真实计次，之后由本人重发，不自动投递。
- 图片在 `data/ai_talk/images/`，历史只保存引用；构造请求时解析成实际图片。清理保护活动引用、待发送、失败投递和未知投递结果；不要手动删除这些文件来“清理运行”。
- `usage.calls` 保存每次调用的真实 token、耗时与状态。上游未提供的输入、输出、缓存读取或缓存写入字段为 `null`，不是零。
- 缓存比例使用有完整输入/缓存字段样本的 `sum(cached_input_tokens) / sum(input_tokens)`，同时看 `cache_coverage`、`cache_covered_calls`、`cache_covered_input_tokens`。缓存字段出现不等于命中，单次命中也不能证明长期缓存策略。

## 6. 部署前检查与实际补验

只读检查不依赖完整机器人启动，不读取会话内容：

```powershell
uv run --no-project --python 3.13 python -X utf8 -B scripts/check_ai_talk_readiness.py
```

在配置就绪的环境执行一次最小文字与 NapCat 状态探测：

```powershell
uv run --no-project --python 3.13 --with openai --with requests python -X utf8 -B scripts/check_ai_talk_readiness.py --probe
```

`--probe` 对每个已配置聊天入口最多发出一次请求，禁止工具，最多 128 个输出 token，传输超时不超过 15 秒，SDK 不重试；NapCat 只查询一次 `/get_status`。脚本不生成图片或发送消息，不将配置、模型回答或错误正文输出到终端。退出码 0 仅表示生成了检查报告，应查看各项状态；脚本运行异常返回 2。该脚本不完成图文、生成或真实投递验收。

配置、依赖和运行加载就绪后，在指定验收群/私聊复用少量无私人内容样例：

| 顺序 | 最小实际操作 | 应记录的证据 |
| --- | --- | --- |
| 1 | 向机器人发送 `#ds 仅回复 OK`，再发一轮会触发慢工具的问答 | 快轮只有最终回复；慢轮超过 15 秒时最多一条等待提示；记录 `send_status` 和最终消息 ID，确认 QQ 客户端可见 |
| 2 | 同 QQ 号换位置或模型追问一条；另一 QQ 号询问同一内容 | 本人接续、另一人隔离、各自来源投递；开关与组合触发按 A01—A06、A17 检查 |
| 3 | 提供两张带清晰文字和不同颜色的无敏感图片，请模型识字、翻译及比较；下一条不附图追问 | 主模型实际回答与源图相符，编号和历史图片可追问；对每个拟启用图文的入口分别记录 |
| 4 | AI 文字生图一次；复用该图做单图编辑，再用两张已有结果做多图编辑；独立 `#gpt` 做一项尚未覆盖的入口检查 | 实际生成/编辑图、源图顺序、共享额度、引用后修改；记录当前图片模型，不因失败盲目重试 |
| 5 | 对已保存图片使用本人重发命令 | 新投递回执，生成操作和成功次数不增加；失败/未知故障只在隔离环境注入 |
| 6 | 检查连续请求和工具回合的实际 usage | 输入、输出、缓存读取/写入字段及覆盖率；缺失字段明确“上游未提供” |

收集必要的结果与数字即可，不导出私人会话、凭据、鉴权地址或大段 Base64。发送、取消、超时、未知结果等故障边界已由受控测试覆盖，无需在正常 QQ 会话中大规模重复制造失败。实际消息检查完成后，用户确认仍单独记录。

2026-11-18 改造验收记录：

| 范围 | 结果 |
| --- | --- |
| 本地回归 | 模拟聊天、图片上游和 NapCat，使用临时 SQLite。通过触发与权限、历史图降级与私聊查询、工具配对与用量、等待提示、投递失败和晚回执、停止后旧结果不写回、图片重发不重复生成或计次，以及独立 PNG/GIF 入口的验证。 |
| 本机只读检查 | DS 已配置，Luna 和生图未配置；数据库缺少 AI 运行表。未探测上游、未启动机器人。 |
| 真实 QQ 与生图 | 待部署就绪后按上表补验。暂无真实消息条数、投递回执或出图结果。 |
