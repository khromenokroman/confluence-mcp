#!/usr/bin/env python3
"""Сервер MCP по stdio: поиск и чтение страниц Confluence Server и Data Center.

Токен доступа в чат не попадает. Модель вызывает этот процесс, запрос в REST делает он.

Настройка из окружения или из файла CONFLUENCE_ENV_FILE:

  CONFLUENCE_URL         базовый адрес, обязателен
  CONFLUENCE_TOKEN       персональный токен, обязателен
  CONFLUENCE_SPACE       ключ пространства, необязателен; пусто значит все видимые
  CONFLUENCE_READ_LIMIT  знаков за одно чтение, по умолчанию 12000
"""

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

SERVER_NAME = "confluence"
SERVER_VERSION = "1.0.0"


def parse_env_file(path):
    env = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.removeprefix("export ").strip()
        env[key] = value.strip().strip('"').strip("'")
    return env


def setting(file_env, key):
    value = os.environ.get(key, "").strip()
    if value:
        return value
    return file_env.get(key, "").strip()


def load_config():
    file_env = {}
    env_file = os.environ.get("CONFLUENCE_ENV_FILE", "").strip()
    if env_file:
        file_env = parse_env_file(env_file)
    base = setting(file_env, "CONFLUENCE_URL").rstrip("/")
    token = setting(file_env, "CONFLUENCE_TOKEN")
    space = setting(file_env, "CONFLUENCE_SPACE")
    if not base or not token:
        raise SystemExit(
            "Задайте CONFLUENCE_URL и CONFLUENCE_TOKEN в окружении или в CONFLUENCE_ENV_FILE."
        )
    if space and not re.fullmatch(r"~?[A-Za-z0-9][A-Za-z0-9_-]*", space):
        raise SystemExit("В CONFLUENCE_SPACE есть недопустимые символы.")
    raw_limit = setting(file_env, "CONFLUENCE_READ_LIMIT") or "12000"
    try:
        read_limit = int(raw_limit)
    except ValueError:
        raise SystemExit("CONFLUENCE_READ_LIMIT должен быть целым числом.")
    read_limit = min(max(read_limit, 1000), 100000)
    return base, token, space, read_limit


BASE, TOKEN, SPACE, READ_LIMIT = load_config()


def api_get(path):
    req = urllib.request.Request(
        BASE + path,
        headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        if tag in ("p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "table"):
            self.parts.append("\n")
        if tag == "td":
            self.parts.append(" | ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if self.skip:
            return
        text = data.strip()
        if text:
            self.parts.append(text + " ")


def html_to_text(html):
    parser = TextExtractor()
    parser.feed(html)
    text = "".join(parser.parts).replace("\xa0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def page_id_of(value):
    match = re.search(r"/pages/(\d+)", value or "")
    if match:
        return match.group(1)
    digits = re.fullmatch(r"\d+", (value or "").strip())
    return digits.group(0) if digits else ""


def cql_word(word):
    return re.sub(r'["\\]+', "", word)


def search(query):
    words = [cql_word(word) for word in query.split()]
    words = [word for word in words if len(word) >= 2][:8]
    if not words:
        return "Пустой запрос."
    expression = " AND ".join(f'text ~ "{word}"' for word in words)
    cql = f"type=page AND {expression}"
    if SPACE:
        cql = f'type=page AND space="{SPACE}" AND {expression}'
    data = api_get("/rest/api/search?" + urllib.parse.urlencode({"cql": cql, "limit": "8"}))
    scope = f"пространство {SPACE}" if SPACE else "все видимые пространства"
    lines = [f"Найдено страниц: {data.get('totalSize', 0)}. Область: {scope}."]
    results = data.get("results") or []
    if not results:
        return lines[0] + " Ничего не найдено."
    for item in results:
        content = item.get("content") or {}
        page_id = content.get("id") or ""
        title = content.get("title") or ""
        webui = (content.get("_links") or {}).get("webui") or ""
        url = BASE + webui if webui else f"{BASE}/pages/viewpage.action?pageId={page_id}"
        excerpt = item.get("excerpt") or ""
        excerpt = excerpt.replace("@@@hl@@@", "").replace("@@@endhl@@@", "")
        excerpt = re.sub(r"\s+", " ", excerpt).strip()
        lines.append(f"\npage_id={page_id}\n{title}\n{url}\n{excerpt[:500]}")
    lines.append("\nДальше вызови confluence_read с page_id нужной страницы.")
    return "\n".join(lines)


def read_page(page_id, offset):
    page_id = page_id_of(page_id)
    if not page_id:
        return "Нужен page_id из confluence_search."
    data = api_get(f"/rest/api/content/{page_id}?expand=body.view,space")
    space = (data.get("space") or {}).get("key") or ""
    if SPACE and space != SPACE:
        return f"Страница {page_id} в пространстве {space}, это не настроенное пространство."
    text = html_to_text(data["body"]["view"]["value"])
    title = data.get("title") or ""
    webui = (data.get("_links") or {}).get("webui") or ""
    url = BASE + webui if webui else f"{BASE}/pages/viewpage.action?pageId={page_id}"
    offset = max(0, offset)
    chunk = text[offset : offset + READ_LIMIT]
    rest = max(0, len(text) - offset - len(chunk))
    tail = (
        f"\n\nЕщё {rest} знаков. Следующий вызов: offset={offset + len(chunk)}."
        if rest
        else ""
    )
    return (
        f"{title}\n{url}\nзнаки {offset}-{offset + len(chunk)} из {len(text)}\n\n{chunk}{tail}"
    )


def tool_description_search():
    if SPACE:
        scope = f"Ищется только пространство {SPACE}."
    else:
        scope = "Ищутся все пространства, которые видит токен."
    return (
        "Поиск страниц Confluence. Токен подставляет сам инструмент, передавать его не нужно. "
        + scope
        + " В query передай слова запроса."
    )


def tool_description_read():
    if SPACE:
        scope = f"Страницы вне пространства {SPACE} не читаются."
    else:
        scope = "Читается любая страница, которую открывает токен."
    return (
        "Прочитать страницу Confluence по page_id из confluence_search. "
        "Токен подставляет сам инструмент. "
        + scope
        + " Длинная страница отдаётся куском, следующий кусок берётся через offset."
    )


def tools():
    return {
        "confluence_search": {
            "description": tool_description_search(),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Слова для поиска, как в строке Confluence",
                    },
                },
                "required": ["query"],
            },
        },
        "confluence_read": {
            "description": tool_description_read(),
            "inputSchema": {
                "type": "object",
                "properties": {
                    "page_id": {
                        "type": "string",
                        "description": "Числовой page_id или URL страницы",
                    },
                    "offset": {
                        "type": "integer",
                        "description": "С какого знака читать, по умолчанию 0",
                    },
                },
                "required": ["page_id"],
            },
        },
    }


def call_tool(name, arguments):
    arguments = arguments or {}
    if name == "confluence_search":
        return search(str(arguments.get("query") or ""))
    if name == "confluence_read":
        offset = arguments.get("offset") or 0
        try:
            offset = int(offset)
        except (TypeError, ValueError):
            offset = 0
        return read_page(str(arguments.get("page_id") or ""), offset)
    raise ValueError(f"неизвестный инструмент {name}")


def send(message):
    data = json.dumps(message, ensure_ascii=False).encode() + b"\n"
    sys.stdout.buffer.write(data)
    sys.stdout.buffer.flush()


def read_message():
    while True:
        line = sys.stdin.buffer.readline()
        if line == b"":
            return None
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith(b"{"):
            return json.loads(stripped.decode())
        if b":" not in stripped:
            continue
        headers = {}
        key, value = stripped.decode().split(":", 1)
        headers[key.strip().lower()] = value.strip()
        while True:
            header = sys.stdin.buffer.readline()
            if header in (b"", b"\r\n", b"\n"):
                break
            key, value = header.decode().split(":", 1)
            headers[key.strip().lower()] = value.strip()
        length = int(headers.get("content-length", "0"))
        if length <= 0:
            return None
        return json.loads(sys.stdin.buffer.read(length).decode())


def handle(message):
    method = message.get("method")
    msg_id = message.get("id")
    if method == "server/discover":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "supportedVersions": ["2026-07-28", "2025-11-25"],
                "capabilities": {"tools": {"listChanged": False}},
                "instructions": tool_description_search(),
                "_meta": {
                    "io.modelcontextprotocol/serverInfo": {
                        "name": SERVER_NAME,
                        "version": SERVER_VERSION,
                    }
                },
            },
        }
    if method == "initialize":
        params = message.get("params") or {}
        version = params.get("protocolVersion") or "2025-11-25"
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method and method.startswith("notifications/"):
        return None
    if method == "tools/list":
        listed = [
            {"name": name, "description": spec["description"], "inputSchema": spec["inputSchema"]}
            for name, spec in tools().items()
        ]
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "tools": listed,
                "resultType": "complete",
                "ttlMs": 0,
                "cacheScope": "private",
            },
        }
    if method == "tools/call":
        params = message.get("params") or {}
        name = params.get("name")
        try:
            text = call_tool(name, params.get("arguments"))
            result = {
                "content": [{"type": "text", "text": text}],
                "isError": False,
                "resultType": "complete",
            }
        except Exception as exc:
            result = {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
                "resultType": "complete",
            }
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    if msg_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": f"метод не поддержан: {method}"},
        }
    return None


def main():
    while True:
        message = read_message()
        if message is None:
            return
        reply = handle(message)
        if reply is not None:
            send(reply)


if __name__ == "__main__":
    main()
