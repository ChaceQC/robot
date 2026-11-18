import hashlib
import datetime
import random
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_core.observability import logger

def get_deterministic_random(user_id, date_str):
    """根据用户ID和日期生成确定的随机种子"""
    raw = f"{user_id}-{date_str}-robot-fortune"
    # 使用 MD5 生成哈希
    h = hashlib.md5(raw.encode('utf-8')).hexdigest()
    # 取前几位转为整数作为种子
    return int(h[:8], 16)

def get_fortune_comment(score):
    if score >= 95: return "欧皇附体，诸事皆宜！今天你是最靓的仔！"
    if score >= 85: return "运势爆棚，记得去买张彩票（不是）。"
    if score >= 70: return "运气不错，心情也会很好哦。"
    if score >= 50: return "平平淡淡才是真，安稳度过每一天。"
    if score >= 30: return "稍微有点水逆，喝杯奶茶压压惊。"
    if score >= 10: return "诸事不顺，建议今天在家躺平。"
    return "大凶之兆... 没事，明天会更好的！"

def fortune_handler(msg: Message):
    try:
        user_id = msg.user_id
        today = datetime.date.today().strftime("%Y-%m-%d")
        
        # 设置随机种子
        seed_val = get_deterministic_random(user_id, today)
        rng = random.Random(seed_val)
        
        # 生成运势数据
        luck_score = rng.randint(0, 100)
        
        # 宜忌列表
        activities = [
            "写代码", "摸鱼", "打游戏", "表白", "买彩票", "喝奶茶", 
            "提交PR", "重构代码", "开会", "吃火锅", "熬夜", "早睡",
            "看番", "学习", "减肥", "剁手", "发呆", "Debug"
        ]
        
        # 随机抽取 2 个宜，2 个忌 (去重)
        selected = rng.sample(activities, 4)
        good = selected[:2]
        bad = selected[2:]
        
        # 幸运色
        colors = ["红色", "蓝色", "绿色", "黄色", "紫色", "粉色", "黑色", "白色", "橙色", "金色"]
        lucky_color = rng.choice(colors)
        
        # 构建消息
        stars = "⭐" * (luck_score // 20 + 1)
        
        resp = f"📅 【今日运势】 {today}\n"
        resp += f"------------------------\n"
        resp += f"📊 运势指数：{luck_score} {stars}\n"
        resp += f"🎨 幸运颜色：{lucky_color}\n"
        resp += f"✅ 宜：{good[0]}、{good[1]}\n"
        resp += f"❎ 忌：{bad[0]}、{bad[1]}\n"
        resp += f"💡 评语：{get_fortune_comment(luck_score)}"

        # 发送消息
        send_list = [(Type.Msg.text, resp)]
        if msg.is_group:
            reply.send_group_msg(msg.group_id, send_list)
        else:
            reply.send_private_msg(msg.user_id, send_list)
            
    except Exception as e:
        logger.logger.error(f"Fortune plugin error: {e}")
        err_msg = [(Type.Msg.text, "运势系统出错了，可能是命运的齿轮卡住了...")]
        if msg.is_group:
            reply.send_group_msg(msg.group_id, err_msg)
        else:
            reply.send_private_msg(msg.user_id, err_msg)

def register(context):
    # 注册文本指令 #运势
    context.command(
        context.CmdType.text,
        fortune_handler,
        "#运势",
        context.Permission.users,
        feature="fortune",
        display_name="今日运势",
        description="按用户和日期生成固定运势。",
    )
