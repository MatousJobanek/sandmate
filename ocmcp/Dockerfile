FROM python:3.13-slim

WORKDIR /app

# Create non-root user for OpenShift compatibility
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Set UV cache directory to a writable location and create it
ENV UV_CACHE_DIR=/tmp/.uv-cache
RUN mkdir -p /tmp/.uv-cache && chown -R appuser:appuser /tmp/.uv-cache && chmod -R 775 /tmp/.uv-cache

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
