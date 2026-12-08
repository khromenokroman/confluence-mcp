# confluence-mcp

Сервер MCP по stdio для Confluence Server и Data Center. Ищет страницы и читает одну страницу. Персональный токен остаётся в окружении: модель его не получает и сама в сеть не ходит.

Ходит в REST Server/Data Center (`/rest/api/search` и `/rest/api/content`) с bearer-токеном. Для Confluence Cloud нужен другой API.

Нужен Python 3.9 или новее. Сторонние пакеты не нужны.

## Настройка

Переменные задаются в окружении или в файле, на который указывает `CONFLUENCE_ENV_FILE`. Уже заданная переменная окружения важнее файла.

| Переменная | Обязательна | Смысл |
|---|---|---|
| `CONFLUENCE_URL` | да | Базовый адрес, без хвоста пути |
| `CONFLUENCE_TOKEN` | да | Персональный токен доступа |
| `CONFLUENCE_SPACE` | нет | Ключ пространства. Пустое значение ищет по всем пространствам, которые видит токен |
| `CONFLUENCE_READ_LIMIT` | нет | Сколько знаков отдаёт одно чтение. По умолчанию 12000, диапазон 1000..100000 |

Формат файла:

```
CONFLUENCE_URL=https://confluence.example.com
CONFLUENCE_TOKEN=your-personal-access-token
```

Файл не класть в репозиторий (`chmod 600`).

## Инструменты

- `confluence_search` принимает `query`, несколько слов. Возвращает page id, заголовок, URL и короткий отрывок.
- `confluence_read` принимает `page_id` (число или URL страницы) и необязательный `offset`. Длинная страница приходит кусками.

Если задан `CONFLUENCE_SPACE`, поиск ограничен этим пространством, а чтение страницы из другого пространства отклоняется.

## OpenCode

```json
"confluence": {
  "type": "local",
  "command": ["python3", "/absolute/path/confluence-mcp.py"],
  "environment": {
    "CONFLUENCE_ENV_FILE": "/absolute/path/confluence.env",
    "CONFLUENCE_SPACE": "DOCS"
  },
  "timeout": 60000
}
```

Таймаут MCP в OpenCode по умолчанию 5 секунд. Поиск в Confluence часто дольше, поэтому `timeout` ставь 60000.

Сервер принимает один JSON-объект на строку и кадры `Content-Length`. OpenCode 2.4 сначала шлёт `server/discover`, потом `tools/list`.

## Другие клиенты

Любой клиент MCP по stdio запускается так:

```
CONFLUENCE_URL=https://confluence.example.com \
CONFLUENCE_TOKEN=your-personal-access-token \
CONFLUENCE_SPACE=DOCS \
python3 confluence-mcp.py
```
