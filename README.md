# confluence-mcp

stdio MCP server for Confluence Server and Data Center. It searches pages and reads one page. The personal access token stays in the environment: the model never receives it and does not open the network itself.

This speaks the Server/Data Center REST API (`/rest/api/search` and `/rest/api/content`) with a bearer token. Confluence Cloud needs a different API.

Python 3.9 or newer. No third-party packages.

## Configuration

Set these in the environment, or put them in a file and point `CONFLUENCE_ENV_FILE` at it. A variable already set in the environment wins over the file.

| Variable | Required | Meaning |
|---|---|---|
| `CONFLUENCE_URL` | yes | Base URL, without a trailing path |
| `CONFLUENCE_TOKEN` | yes | Personal access token |
| `CONFLUENCE_SPACE` | no | Space key. Empty searches every space the token can see |
| `CONFLUENCE_READ_LIMIT` | no | Characters returned by one read. Default 12000, range 1000..100000 |

File format:

```
CONFLUENCE_URL=https://confluence.example.com
CONFLUENCE_TOKEN=your-personal-access-token
```

Keep that file out of the repository (`chmod 600`).

## Tools

- `confluence_search` takes `query`, a few words. It returns page id, title, URL and a short excerpt.
- `confluence_read` takes `page_id` (a number or a page URL) and optional `offset`. A long page comes back in chunks.

When `CONFLUENCE_SPACE` is set, search is limited to that space and a read of another space is refused.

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

OpenCode's default MCP timeout is 5 seconds. A Confluence search often needs longer, so set `timeout` to 60000.

The server accepts one JSON object per line and also `Content-Length` frames. OpenCode 2.4 probes with `server/discover` before `tools/list`.

## Other clients

Any client that speaks MCP over stdio can run:

```
CONFLUENCE_URL=https://confluence.example.com \
CONFLUENCE_TOKEN=your-personal-access-token \
CONFLUENCE_SPACE=DOCS \
python3 confluence-mcp.py
```
