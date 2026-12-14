# One small image for the lab's MCP tools, each served to Open WebUI as OpenAPI by mcpo.
FROM python:3.12-slim
RUN pip install --no-cache-dir mcpo mcp-server-time mcp-server-fetch duckdb && useradd -u 10001 -m tools
COPY lab_tools.py /app/lab_tools.py
USER 10001
WORKDIR /home/tools
RUN python -c "import duckdb; duckdb.connect().execute('INSTALL vss')"
