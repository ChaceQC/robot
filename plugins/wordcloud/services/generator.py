from __future__ import annotations

import base64
import collections
import math
import re
import threading
from io import BytesIO

import jieba
import matplotlib
import matplotlib.pyplot as plt
from wordcloud import WordCloud
from pathlib import Path

from robot_napcat.message import Message
from robot_core.foundation.types import Type
from robot_napcat.api.utils import reply


cloud_lock = threading.Lock()
RESOURCE_DIR = Path(__file__).resolve().parents[1] / "resources"


def _load_dicts() -> None:
    jieba.load_userdict(str(RESOURCE_DIR / "custom_dict.txt"))
    jieba.load_userdict(str(RESOURCE_DIR / "game_dict.txt"))
    jieba.load_userdict(str(RESOURCE_DIR / "merge.txt"))


def _segment_text(text: str) -> list[str]:
    _load_dicts()
    seg_list = jieba.cut(text, cut_all=False, HMM=True)
    words = [word for word in seg_list if word not in {"", " "}]
    with open(RESOURCE_DIR / "stopwords.txt", encoding="utf-8") as f:
        stopwords = [line.strip() for line in f.readlines()]
    return [word for word in words if word not in stopwords]


def _messages_to_text(messages: list[dict], *, user_id: str | None = None) -> str:
    text_data = []
    for item in messages:
        if user_id is not None and str(item["user_id"]) != user_id:
            continue
        text_msg = ""
        for segment in item["message"]:
            if segment["type"] == Type.Msg.text:
                text_msg += segment["data"]["text"]
        text_data.append(text_msg.replace("\n", "").replace(" ", ""))
    cleaned = [re.sub(r"[^a-zA-Z0-9\u4e00-\u9fa5]", "", text) for text in text_data]
    return " ".join(cleaned)


def _render_base64(text: str) -> str:
    words = _segment_text(text)
    word_counts = collections.Counter(words)
    weighted_word_counts = {word: math.sqrt(count) for word, count in word_counts.items()}
    my_cloud = WordCloud(
        background_color="white",
        width=600,
        height=400,
        max_words=100,
        font_path="simhei.ttf",
        max_font_size=70,
        min_font_size=10,
        random_state=50,
    ).generate_from_frequencies(weighted_word_counts)

    matplotlib.use("Agg")
    plt.imshow(my_cloud, interpolation="bilinear")
    plt.axis("off")
    plt.margins(2, 2)
    plt.tight_layout(pad=2)

    buffer = BytesIO()
    plt.savefig(buffer, format="jpg", bbox_inches="tight", pad_inches=0)
    plt.close()
    buffer.seek(0)
    return base64.b64encode(buffer.read()).decode("utf-8")


def send_wordcloud(msg: Message, *, count: int, only_user: bool = False) -> None:
    with cloud_lock:
        if not msg.is_group:
            return
        data = reply.get_group_msg_history(group_id=msg.group_id, count=count)
        img_base64 = _render_base64(
            _messages_to_text(data["messages"], user_id=msg.user_id if only_user else None)
        )
        for _ in range(2):
            try:
                reply.send_group_msg(
                    group_id=msg.group_id,
                    messages=[
                        (Type.Msg.reply, msg.message_id),
                        (Type.Msg.image, f"data:image/jpeg;base64,{img_base64}"),
                    ],
                )
                return
            except Exception:
                pass
        reply.send_group_msg(
            group_id=msg.group_id,
            messages=[
                (Type.Msg.reply, msg.message_id),
                (Type.Msg.text, "发送失败"),
            ],
        )
