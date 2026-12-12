FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md requirements.txt main.py cli.py ./
COPY core ./core
COPY exporters ./exporters
COPY mcp_tools ./mcp_tools
COPY plugin/plugin.xml ./plugin/plugin.xml
COPY plugin/lib/mcp-plugin.jar ./plugin/lib/mcp-plugin.jar
COPY plugin/icons ./plugin/icons

RUN pip install --no-cache-dir -r requirements.txt

ENTRYPOINT ["python", "main.py"]
