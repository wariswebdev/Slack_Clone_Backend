# Multi-stage Dockerfile for development and production
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PATH="/usr/local/bin:/home/appuser/.local/bin:${PATH}"

# Install system dependencies
RUN apt-get update && apt-get install -y \
    build-essential \
    libpq-dev \
    curl \
    nodejs \
    npm \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Create and set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt && \
    python -m pip show prisma && \
    python -c "import sys; import shutil; p=shutil.which('prisma-client-py') or ''; print(p)"

## Note: Global Prisma CLI install is not required; python -m prisma wraps the CLI

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p /app/logs /app/uploads

# Create non-root user
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Create cache directory for Prisma
RUN mkdir -p /home/appuser/.cache && chown -R appuser:appuser /home/appuser

# Generate Prisma client as root (before switching to appuser)
RUN python -m prisma generate

# Fix Prisma binary permissions - copy to app directory
RUN cp -r /root/.cache/prisma-python /home/appuser/.cache/ && \
    chown -R appuser:appuser /home/appuser/.cache

# Also copy to the expected location for Prisma
RUN mkdir -p /home/appuser/.cache/prisma-python/binaries/5.8.0/0a83d8541752d7582de2ebc1ece46519ce72a848/node_modules/prisma && \
    cp /root/.cache/prisma-python/binaries/5.8.0/0a83d8541752d7582de2ebc1ece46519ce72a848/node_modules/prisma/query-engine-debian-openssl-3.0.x /home/appuser/.cache/prisma-python/binaries/5.8.0/0a83d8541752d7582de2ebc1ece46519ce72a848/node_modules/prisma/ && \
    chown -R appuser:appuser /home/appuser/.cache

# Create symlink from root cache to user cache (Prisma still looks in root)
RUN ln -sf /home/appuser/.cache/prisma-python /root/.cache/prisma-python

# Set environment variables to use the copied binaries
ENV PRISMA_CACHE_DIR=/home/appuser/.cache/prisma-python
ENV PRISMA_QUERY_ENGINE_BINARY=/home/appuser/.cache/prisma-python/binaries/5.8.0/0a83d8541752d7582de2ebc1ece46519ce72a848/node_modules/prisma/query-engine-debian-openssl-3.0.x

RUN chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Development stage
FROM base as development

# Install development dependencies
RUN pip install --no-cache-dir pytest pytest-asyncio pytest-cov pytest-watch black isort flake8 mypy bandit safety

# Keep running as root for development (easier file permissions)
USER root

# Default command for development
CMD ["python", "run_dev.py"]

# Production stage
FROM base as production

# Default command for production
CMD ["python", "run_prod.py"]