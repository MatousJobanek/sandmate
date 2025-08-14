FROM python:3.13-slim

WORKDIR /app

RUN pip install uv

COPY ../pyproject.toml uv.lock* ./

RUN uv sync --frozen

COPY ocmcp .

EXPOSE 8001

CMD ["uv", "run", "python", "main.py"]
