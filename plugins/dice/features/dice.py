import re
import random
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_core.observability import logger

def roll_handler(msg: Message):
    text = msg.raw_message.strip()
    
    # 正则匹配指令：#roll, #r, #骰子，后面可选接参数
    # 格式支持：
    # #roll (默认 1d100)
    # #roll 50 (1d50)
    # #roll 3d6 (3个6面骰)
    # #roll 3d6 攻击判定 (带原因)
    
    match = re.match(r"^#(roll|r|骰子)\s*(.*)$", text, re.IGNORECASE)
    if not match:
        return

    args = match.group(2).strip()
    
    # 默认值
    count = 1
    sides = 100
    reason = ""

    try:
        if args:
            # 尝试分割 骰子参数 和 原因
            # 假设第一个空格前是骰子参数，后面是原因
            parts = args.split(maxsplit=1)
            potential_dice = parts[0]
            
            parsed = False
            
            # 检查是否是 xdy 格式
            if 'd' in potential_dice.lower():
                d_parts = potential_dice.lower().split('d')
                if len(d_parts) == 2:
                    # 处理 "d20" (1d20) 或 "3d6"
                    c_str = d_parts[0]
                    s_str = d_parts[1]
                    
                    if c_str.isdigit():
                        count = int(c_str)
                    elif c_str == "":
                        count = 1
                        
                    if s_str.isdigit():
                        sides = int(s_str)
                        parsed = True
            
            # 检查是否纯数字 (作为面数)
            elif potential_dice.isdigit():
                sides = int(potential_dice)
                parsed = True
                
            if parsed:
                if len(parts) > 1:
                    reason = parts[1]
            else:
                # 如果解析失败，说明整个 args 可能都是原因，或者格式不对
                # 这里假设如果第一个词不是骰子格式，则整个都是原因，使用默认 1d100
                reason = args
                count = 1
                sides = 100

        # 限制范围，防止滥用
        count = max(1, min(count, 50))      # 最多 50 个骰子
        sides = max(1, min(sides, 10000))   # 最大 10000 面

        # 投掷
        rolls = [random.randint(1, sides) for _ in range(count)]
        total = sum(rolls)
        
        # 构建回复
        resp = f"🎲 投掷结果"
        if reason:
            resp += f" ({reason})"
        resp += "：\n"
        
        if count == 1:
            resp += f"D{sides} = {total}"
        else:
            # 如果骰子太多，就不显示详细列表了
            if count > 10:
                resp += f"{count}D{sides} = {total}"
            else:
                details = "+".join(map(str, rolls))
                resp += f"{count}D{sides} = {details} = {total}"
        
        # 发送
        send_list = [(Type.Msg.text, resp)]
        if msg.is_group:
            reply.send_group_msg(msg.group_id, send_list)
        else:
            reply.send_private_msg(msg.user_id, send_list)

    except Exception as e:
        logger.logger.error(f"Dice plugin error: {e}")
        # 出错时不回复，或者回复一个简单的错误提示

def check_dice_trigger(text: str):
    return re.match(r"^#(roll|r|骰子)", text, re.IGNORECASE) is not None

def register(context):
    context.command(
        context.CmdType.re,
        roll_handler,
        check_dice_trigger,
        context.Permission.users,
        feature="dice",
        display_name="骰子",
        description="骰子表达式与随机点数。",
    )
