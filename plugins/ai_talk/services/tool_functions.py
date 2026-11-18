from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
from datetime import datetime
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from urllib.parse import SplitResult, urljoin, urlsplit, urlunsplit

from plugins.ai_talk.services.tool_registry import ToolContext, ToolFailure, ToolResult


def now_time(context: ToolContext) -> ToolResult:
    context.remaining()
    return ToolResult(True, {"datetime": datetime.now().astimezone().isoformat(timespec="seconds")})


def web_search(context: ToolContext, query: str) -> ToolResult:
    from ddgs import DDGS

    results = DDGS(timeout=max(1, int(context.remaining()))).text(
        query, max_results=10, backend="bing", region="cn-zh", safesearch="on",
    )
    context.remaining()
    rows = [{
        "title": str(item.get("title") or "")[:300],
        "summary": str(item.get("body") or "")[:1500],
        "url": str(item.get("href") or "")[:4096],
    } for item in (results or [])[:10]]
    sources = tuple({"url": item["url"], "title": item["title"]} for item in rows if item["url"].startswith(("http://", "https://")))
    return ToolResult(True, {"results": rows, "message": "" if rows else "未找到相关结果。"}, sources=sources)


def get_gold_price(context: ToolContext) -> ToolResult:
    import requests

    url = "https://hq.sinajs.cn/list=hf_XAU"
    with requests.get(url, headers={"Referer": "https://finance.sina.com.cn"}, timeout=min(5.0, context.remaining())) as response:
        response.raise_for_status()
        match = re.search(r'=\s*"([^",]+)', response.text)
    context.remaining()
    try:
        price = Decimal(match.group(1)) if match else Decimal("NaN")
        if not price.is_finite() or price <= 0:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ToolFailure("invalid_tool_response", "金价服务未返回有效价格。") from None
    return ToolResult(True, {"price": str(price), "currency": "USD", "unit": "troy_ounce"}, sources=({"url": url, "title": "新浪国际现货黄金行情"},))


class _PageText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.hidden = 0
        self.in_title = False
        self.title: list[str] = []
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in {"script", "style", "noscript", "svg", "template"}:
            self.hidden += 1
        if tag == "title":
            self.in_title = True
        if tag in {"p", "div", "br", "li", "h1", "h2", "h3", "tr", "article", "section"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg", "template"}:
            self.hidden = max(0, self.hidden - 1)
        if tag == "title":
            self.in_title = False
        if tag in {"p", "div", "li", "h1", "h2", "h3", "tr", "article", "section"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            (self.title if self.in_title else self.parts).append(data)


def _public_address(url: str) -> tuple[SplitResult, str, int]:
    try:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
        if parts.scheme not in {"http", "https"} or not parts.hostname or parts.username or parts.password or port not in {80, 443}:
            raise ValueError
        if any(ord(char) < 33 for char in url) or "\\" in url:
            raise ValueError
        addresses = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
        if not addresses or any(
            not ipaddress.ip_address(item[4][0]).is_global or ipaddress.ip_address(item[4][0]).is_multicast
            for item in addresses
        ):
            raise ValueError
        # 连接使用已校验的 IP；HTTPS 仍按原主机名验证证书，避免二次 DNS 解析。
        addresses.sort(key=lambda item: item[0] != socket.AF_INET)
        return parts, addresses[0][4][0], port
    except (ValueError, UnicodeError):
        raise ToolFailure("invalid_url", "只支持无认证信息、使用标准端口的公开 HTTP(S) 网页。") from None


def _fetch_page(context: ToolContext, url: str) -> tuple[str, str, str]:
    for redirect in range(4):
        parts, address, port = _public_address(url)
        timeout = min(5.0, context.remaining())
        connection = http.client.HTTPConnection(parts.hostname, port, timeout=timeout)
        try:
            connection.sock = socket.create_connection((address, port), timeout=timeout)
            if parts.scheme == "https":
                connection.sock = ssl.create_default_context().wrap_socket(connection.sock, server_hostname=parts.hostname)
            connection.request("GET", urlunsplit(("", "", parts.path or "/", parts.query, "")), headers={
                "User-Agent": "Robot-ai-talk/3", "Accept": "text/html,text/plain,application/xhtml+xml",
                "Accept-Encoding": "identity", "Connection": "close",
            })
            response = connection.getresponse()
            if response.status in {301, 302, 303, 307, 308}:
                location = response.getheader("Location")
                if not location or redirect == 3:
                    raise ToolFailure("redirect_limit", "网页重定向次数超限或目标缺失。")
                url = urljoin(url, location)
                continue
            if response.status != 200:
                raise ToolFailure("web_http_error", f"网页返回 HTTP {response.status}。", retryable=response.status == 429 or response.status >= 500)
            media_type = response.headers.get_content_type()
            if media_type not in {"text/html", "application/xhtml+xml", "text/plain", "text/markdown"}:
                raise ToolFailure("unsupported_content", "该地址不是支持的网页正文类型。")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ToolFailure("unsupported_encoding", "该网页未提供可受限读取的未压缩正文。")
            payload = bytearray()
            while True:
                context.remaining()
                chunk = response.read(16384)
                if not chunk:
                    break
                payload.extend(chunk)
                if len(payload) > 1024 * 1024:
                    raise ToolFailure("page_too_large", "网页正文超过 1 MiB 读取上限。")
            try:
                content = payload.decode(response.headers.get_content_charset() or "utf-8", errors="replace")
            except LookupError:
                content = payload.decode("utf-8", errors="replace")
            title = ""
            if media_type in {"text/html", "application/xhtml+xml"}:
                parser = _PageText()
                parser.feed(content)
                title = "".join(parser.title).strip()[:300]
                content = "\n".join(re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).splitlines() if line.strip())
            if not content.strip():
                raise ToolFailure("empty_page", "网页没有可读取的正文，可能需要登录或 JavaScript 渲染。")
            context.remaining()
            return url, title, content
        finally:
            connection.close()
    raise ToolFailure("redirect_limit", "网页重定向次数超限。")


def read_webpage(context: ToolContext, reference: str, offset: int) -> ToolResult:
    if reference.startswith("result:"):
        content = context.resources.get(reference)
        if content is None:
            raise ToolFailure("resource_unavailable", "内容引用不属于本轮或已失效；请依据来源 URL 重新读取。")
        if offset >= len(content):
            raise ToolFailure("invalid_offset", "读取位置超出内容范围。")
        end = min(len(content), offset + max(128, (context.max_result_chars - 700) // 2))
        return ToolResult(True, {
            "text": content[offset:end], "offset": offset, "total_chars": len(content),
            "next_read": {"reference": reference, "offset": end} if end < len(content) else None,
        })
    url, title, content = _fetch_page(context, reference)
    if offset >= len(content):
        raise ToolFailure("invalid_offset", "读取位置超出网页正文范围。")
    return ToolResult(True, content[offset:], sources=({"url": url, "title": title},))
