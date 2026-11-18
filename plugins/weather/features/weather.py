import requests
from robot_core.configuration.vmy import get_vmy_api_token
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_core.observability import logger

PLUGIN_DEPENDENCIES = ["requests"]


def get_weather(msg: Message):
    # 1. 提取城市（支持 #天气 上海 这种格式）
    parts = msg.raw_message.split(" ")
    city = parts[1] if len(parts) > 1 else "北京市"

    # 你的 API 地址
    token = get_vmy_api_token()
    url = f"https://openapi.52vmy.cn/api/query/tian?token={token}&city={city}"

    try:
        response = requests.get(url, timeout=5)
        data = response.json()

        # print(data)

        if data.get("code") == 200:
            info = data["data"]
            curr = info["current"]

            # --- 第一部分：基础天气信息 ---
            res_str = f"🌤️ 【{info['city']}】实时天气报告\n"
            res_str += f"📅 日期：{curr['date']} {curr['time']}\n"
            res_str += f"🌡️ 气温：{curr['temp']}℃ (低温 {curr['tempn']}℃)\n"
            res_str += f"☁️ 天气：{curr['weather']} | 💧 湿度：{curr['humidity']}\n"
            res_str += f"🌬️ 风向：{curr['wind']} ({curr['windSpeed']})\n"
            res_str += f"💨 空气质量：{curr['air']} (PM2.5: {curr['air_pm25']})\n"
            res_str += f"🚗 限行尾号：{curr.get('limitnumber', '无')}\n"
            res_str += "----------------------------\n"

            # --- 第二部分：全量生活指数提取 ---
            res_str += "📊 生活建议指南：\n"
            living_list = info.get("living", [])

            # 我们筛选出一些比较有用的指数，避免消息过长（也可以全发）
            useful_indices = [
                "穿衣指数", "感冒指数", "紫外线强度指数", "洗车指数",
                "运动指数", "晾晒指数", "心情指数", "约会指数"
            ]

            for item in living_list:
                if item['name'] in useful_indices:
                    # 使用 emoji 修饰不同的指数
                    emoji = "💡"
                    if "穿衣" in item['name']:
                        emoji = "👕"
                    elif "感冒" in item['name']:
                        emoji = "💊"
                    elif "紫外线" in item['name']:
                        emoji = "☀️"
                    elif "洗车" in item['name']:
                        emoji = "💦"
                    elif "运动" in item['name']:
                        emoji = "🏃"
                    elif "心情" in item['name']:
                        emoji = "😊"

                    res_str += f"{emoji} {item['name']}：{item['index']}\n"
                    res_str += f"   └ {item['tips']}\n"

            # 3. 发送消息
            target_id = msg.group_id if msg.is_group else msg.user_id
            send_func = reply.send_group_msg if msg.is_group else reply.send_private_msg

            send_func(target_id, [(Type.Msg.text, res_str.strip())])

        else:
            msg_text = f"❌ 查询失败：{data.get('msg', '未知错误')}"
            reply.send_group_msg(msg.group_id, [(Type.Msg.text, msg_text)]) if msg.is_group else None

    except Exception as e:
        logger.logger.error(f"天气插件出错: {e}")


def register(context):
    context.command(
        context.CmdType.text,
        get_weather,
        "#天气",
        context.Permission.users,
        feature="weather",
        display_name="天气",
        description="查询城市天气。",
    )
