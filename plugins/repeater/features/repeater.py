import threading  # 导入线程库
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply

# 用于记录每个群的复读状态
group_states = {}
# 初始化一个全局锁
states_lock = threading.Lock()


def get_msg_fingerprint(msg_messages: list) -> str:
    """生成消息指纹：只提取文本、图片file、表情id、At对象、回复ID"""
    fp_parts = []
    for i in msg_messages:
        m_type = i["type"]
        data = i["data"]
        if m_type == Type.Msg.text:
            fp_parts.append(f"T:{data.get('text', '').strip()}")
        elif m_type == Type.Msg.image:
            fp_parts.append(f"I:{data.get('file', '')}")
        elif m_type == Type.Msg.face:
            fp_parts.append(f"F:{data.get('id', '')}")
        elif m_type == Type.Msg.at:
            fp_parts.append(f"A:{data.get('qq', '')}")
        elif m_type == Type.Msg.reply:
            fp_parts.append(f"R:{data.get('id', '')}")
    return "|".join(fp_parts)


def repeater_func(msg: Message):
    if not msg.is_group or msg.user_id == msg.self_id:
        return

    gid = msg.group_id
    current_fp = get_msg_fingerprint(msg.messages)
    if not current_fp:
        return

    # --- 关键修改：进入锁保护区 ---
    with states_lock:
        if gid not in group_states:
            group_states[gid] = {"last_fp": "", "count": 0, "bot_responded": False, "last_msg_list": []}

        state = group_states[gid]

        if current_fp == state["last_fp"]:
            state["count"] += 1
        else:
            state["last_fp"] = current_fp
            state["count"] = 1
            state["bot_responded"] = False

            repeat_data = []
            for i in msg.messages:
                m_type = i["type"]
                d = i["data"]
                if m_type == Type.Msg.text:
                    repeat_data.append((Type.Msg.text, d.get("text", "")))
                elif m_type == Type.Msg.reply:
                    repeat_data.append((Type.Msg.reply, d.get("id", "")))
                elif m_type == Type.Msg.at:
                    repeat_data.append((Type.Msg.at, d.get("qq", "")))
                elif m_type == Type.Msg.image:
                    repeat_data.append((Type.Msg.image, d.get("file", "")))
                elif m_type == Type.Msg.face:
                    repeat_data.append((Type.Msg.face, d.get("id", "")))
            state["last_msg_list"] = repeat_data

        # 检查是否触发复读逻辑
        should_repeat = False
        if state["count"] >= 3 and not state["bot_responded"]:
            should_repeat = True
            state["bot_responded"] = True
            # 获取需要发送的消息副本，防止在发送过程中被后续线程修改
            msg_to_send = state["last_msg_list"]

    # --- 退出锁保护区后再执行网络IO（发送消息） ---
    # 这样可以减少锁占用的时间，提高并发效率
    if should_repeat:
        reply.send_group_msg(group_id=gid, messages=msg_to_send)


def register(context):
    context.command(
        context.CmdType.text,
        repeater_func,
        "",
        context.Permission.users,
        feature="repeater",
        display_name="复读",
        description="检测群内重复消息并跟随复读。",
    )
