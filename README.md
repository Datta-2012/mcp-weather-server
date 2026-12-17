# MCP Weather Server

## Run locally

From the project root, sync the project dependencies:

```powershell
uv sync
```

To open the MCP Inspector for development (with automatic reload):

```powershell
uv run fastmcp dev inspector src\mcp_weather_server\mcp_weather_server.py
```

To run the server directly over stdio:

```powershell
uv run fastmcp run src\mcp_weather_server\mcp_weather_server.py
```

The stdio server stays running while its MCP client is connected. Stop it with
`Ctrl+C`.

The installed project command also starts the server:

```powershell
uv run mcp-weather-server
```