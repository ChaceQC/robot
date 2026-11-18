import re
import requests
from bs4 import BeautifulSoup

from plugins.media.bilibili.client import ck_str_to_dict, get_saved_cookies
from plugins.media.bilibili.data import header
from plugins.media.bilibili.wbi import get_w_rid_and_wts
from robot_core.foundation.types import Type


def search_all(keyword: str) -> tuple[list[dict], list[dict], list[dict]]:
    with requests.Session() as session:
        session.headers.update(header)
        session.cookies.update(get_saved_cookies())
        _, query = get_w_rid_and_wts(
            {'keyword': keyword},
            session=session,
            headers=header,
            require_login=True,
        )
        search_url: str = f"https://api.bilibili.com/x/web-interface/wbi/search/all/v2?{query}"

        resp = session.get(url=search_url, timeout=(5, 30))
        resp.raise_for_status()
        resp_json = resp.json()
    result: list = resp_json['data']['result']

    bangumi: list = []
    bili_user: list = []
    video: list = []

    for item in result:
        if item['result_type'] == 'media_bangumi':
            bangumi = item['data']
        elif item['result_type'] == 'bili_user':
            bili_user = item['data']
        elif item['result_type'] == 'video':
            video = item['data']

    bili_user_simp: list = []
    video_simp: list = []
    bangumi_simp: list = []

    for item in bili_user:
        bili_user_simp.append(
            {
            'mid': item['mid'],
            'uname': item['uname'],
            'usign': item['usign'],
            'fans': item['fans'],
            'videos': item['videos'],
            'upic': f"https:{item['upic']}",
            'uspace': f"https://space.bilibili.com/{item['mid']}"
            }
        )

    for item in video:
        video_simp.append(
            {
            'author': item['author'],
            'title': BeautifulSoup(item['title'], "html.parser").get_text(),
            'arcurl': item['arcurl'],
            'bvid': item['bvid'],
            'pic': f"https:{item['pic']}",
            'description': item['description']
            }
        )

    for item in bangumi:
        bangumi_simp.append(
            {
            'title': BeautifulSoup(item['title'], "html.parser").get_text(),
            'cover': item['cover'],
            'goto_url': item['goto_url'],
            'desc': item['desc']
            }
        )
    return video_simp, bili_user_simp, bangumi_simp

def build_result_list(items: list[dict], text_template: str, image_key: str,
                      head_text: str, none_text: str = "暂无") -> list[tuple[str, str]]:
    """
    :param items: 项目条例
    :param text_template: 构建模板
    :param image_key: 封面key
    :param head_text: 头消息（表明类型）
    :param none_text: 不存在的消息
    :return: 构造后消息列表
    """
    result = [(Type.Msg.text, head_text)]
    if not items:
        result.append((Type.Msg.text, none_text))
    else:
        for item in items:
            keys = re.findall(r'\{(\w+)}', text_template)
            format_args = {key: str(item.get(key, '')) for key in keys}
            formatted_text: str = text_template.format(**format_args)
            result.append((Type.Msg.text, formatted_text))
            img_url: str = item.get(image_key)
            if img_url:
                result.append((Type.Msg.image, img_url))

    return result

def search_to_str(search_result: tuple[list[dict], list[dict], list[dict]]) -> tuple[list[tuple[str, str]], list[tuple[str, str]], list[tuple[str, str]]]:
    """
    :param search_result: 搜索结果（视频、用户、番剧）
    :return: 搜索结果字符串列表
    """
    video_simp, bili_user_simp, bangumi_simp = search_result

    video: list = build_result_list(video_simp, "作者：{author}\n\n标题：\n{title}\n\n简介：\n{description}\n\n链接：{arcurl}\n",
                                    'pic', "视频")
    bili_user: list = build_result_list(bili_user_simp, "用户名：{uname}\n\n简介：\n{usign}\n\n粉丝数：{fans} 视频数：{videos}\n\n链接：{uspace}\n",
                                        'upic', "用户")
    bangumi: list = build_result_list(bangumi_simp, "标题：{title}\n\n简介：\n{desc}\n\n链接：{goto_url}\n",
                                      'cover', "番剧")

    return video, bili_user, bangumi


if __name__ == "__main__":
    print(search_to_str(search_all("洛天依")))
