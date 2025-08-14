FROM python:3.13-slim

WORKDIR /app

# Create non-root user for OpenShift compatibility
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Disable UV cache to avoid OpenShift permission issues
ENV UV_NO_CACHE=1

# Install uv and sync dependencies as root first
RUN pip install uv

COPY ../pyproject.toml uv.lock* ./

RUN uv sync --frozen

COPY ocmcp .

# Change ownership of app directory to appuser
RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

EXPOSE 8001

CMD ["uv", "run", "python", "main.py"]
