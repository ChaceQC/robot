import requests
import random
from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
from robot_core.observability import logger

PLUGIN_DEPENDENCIES = ["requests"]

# --- 功能函数 ---

def get_hitokoto():
    """获取一言"""
    try:
        resp = requests.get("https://v1.hitokoto.cn/", timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            return f"『{data['hitokoto']}』\n——{data['from']}"
    except Exception as e:
        logger.logger.error(f"Hitokoto error: {e}")
        pass
    return "生活明朗，万物可爱。"

def get_what_to_eat():
    """今天吃什么"""
    foods = [
        "麻辣烫", "火锅", "烧烤", "炸鸡", "汉堡", "披萨", "寿司", "拉面", "炒饭", 
        "盖浇饭", "黄焖鸡", "烤鱼", "酸菜鱼", "冒菜", "串串", "螺蛳粉", "凉皮", 
        "肉夹馍", "羊肉汤", "牛肉面", "米线", "肯德基", "麦当劳", "必胜客", 
        "沙县小吃", "兰州拉面", "大盘鸡", "小龙虾", "烤鸭", "自助餐", "西北风"
    ]
    return f"🍽️ 既然犹豫不决，不如去吃：{random.choice(foods)} 吧！"

def get_animal_image(is_cat=True):
    """获取猫猫/狗狗图片"""
    url = "https://api.thecatapi.com/v1/images/search" if is_cat else "https://dog.ceo/api/breeds/image/random"
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            if is_cat and isinstance(data, list) and len(data) > 0:
                return data[0]['url']
            elif not is_cat and isinstance(data, dict) and data.get("status") == "success":
                return data.get("message")
    except Exception as e:
        logger.logger.error(f"Animal API error: {e}")
        pass
    return None

# --- 消息处理 ---

def fun_handler(msg: Message):
    text = msg.raw_message.strip()

    resp_msg = []

    if "#一言" in text:
        resp_msg.append((Type.Msg.text, get_hitokoto()))

    elif "#吃什么" in text:
        resp_msg.append((Type.Msg.text, get_what_to_eat()))

    elif "#猫猫" in text:
        img_url = get_animal_image(is_cat=True)
        if img_url:
            resp_msg.append((Type.Msg.image, img_url))
        else:
            resp_msg.append((Type.Msg.text, "喵？图片加载失败了..."))

    elif "#狗狗" in text:
        img_url = get_animal_image(is_cat=False)
        if img_url:
            resp_msg.append((Type.Msg.image, img_url))
        else:
            resp_msg.append((Type.Msg.text, "汪！图片跑丢了..."))

    if resp_msg:
        if msg.is_group:
            reply.send_group_msg(group_id=msg.group_id, messages=resp_msg)
        else:
            reply.send_private_msg(user_id=msg.user_id, messages=resp_msg)

def check_fun_trigger(text: str):
    """检查是否触发娱乐功能"""
    triggers = ["#一言", "#吃什么", "#猫猫", "#狗狗"]
    for t in triggers:
        if t in text:
            return True
    return False

def register(context):
    context.command(
        context.CmdType.re,
        fun_handler,
        check_fun_trigger,
        context.Permission.users,
        feature="fun",
        display_name="趣味合集",
        description="一言、吃什么、猫图、狗图等趣味命令。",
    )

if __name__ == "__main__":
    print(get_hitokoto())
    print(get_animal_image(True))
    print(get_animal_image(False))
