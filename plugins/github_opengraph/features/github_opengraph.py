from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply
import requests
from bs4 import BeautifulSoup

PLUGIN_DEPENDENCIES = ["requests", {"module": "bs4", "package": "beautifulsoup4"}]


def get_github_preview(repo_url):
    # 模拟浏览器访问，否则可能被拦截
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    response = requests.get(repo_url, headers=headers)

    if response.status_code == 200:
        soup = BeautifulSoup(response.text, 'html.parser')
        # 获取 Open Graph 协议中的图片链接
        og_image = soup.find("meta", property="og:image")
        if og_image:
            return og_image["content"]
    return None

def has_github_url(text: str):
    # 正则判断 含有 https://github.com/
    import re
    pattern = re.compile(r'https?://github\.com/[a-zA-Z0-9_-]+/[a-zA-Z0-9_.-]+')
    return pattern.findall(text)

def get_github_url(text: str):
    # 从字符串中提取 GitHub URL
    m = has_github_url(text)
    if m:
        return list(dict.fromkeys(m))
    else:
        return None


def github_preview(msg: Message):
    if msg.user_id == msg.self_id:
        return

    github_url = get_github_url(msg.raw_message)
    img = [get_github_preview(i) for i in github_url]

    send_list = []
    for i in range(len(img)):
        if img[i]:
            send_list.append((Type.Msg.text, f"{github_url[i]}\n"))
            send_list.append((Type.Msg.image, img[i]))
        else:
            send_list.append((Type.Msg.text, f"解析失败：{github_url[i]}\n！"))

    if msg.is_group:
        reply.send_group_msg(group_id=msg.group_id, messages=send_list)
    else:
        reply.send_private_msg(user_id=msg.user_id, messages=send_list)

def register(context):
    context.command(
        context.CmdType.re,
        github_preview,
        has_github_url,
        context.Permission.users,
        feature="github_opengraph",
        display_name="GitHub 预览",
        description="识别 GitHub 仓库链接并发送 OpenGraph 预览图。",
    )
