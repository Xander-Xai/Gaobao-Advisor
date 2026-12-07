# 基于 Python 3.11 slim
FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 系统依赖（sqlite3 等）。同时升级基础镜像中已发布安全修复的 OS 包，
# 否则发布门的 HIGH/CRITICAL 扫描会因 openssl/libssl/libzstd 等旧版本失败。
RUN apt-get update && apt-get install -y --no-install-recommends \
    sqlite3 curl && \
    apt-get upgrade -y && \
    rm -rf /var/lib/apt/lists/*

# 复制锁定依赖并安装（确保构建可重复性）。
# 先升级打包工具链，修复基础镜像自带的 wheel/jaraco.context 等已知 HIGH CVE；
# 应用依赖仍严格来自 requirements.lock。
COPY requirements.lock .
RUN python -m pip install --no-cache-dir --upgrade pip setuptools wheel jaraco.context && \
    pip install --no-cache-dir -r requirements.lock

# 复制项目代码（排除 .git, data, .env 等通过 .dockerignore）
COPY . .

# 创建 data 目录并设置权限
RUN mkdir -p data && chmod 700 data

# 创建非特权用户并设置权限
RUN useradd -m appuser && chown -R appuser:appuser /app

# 环境变量（运行时通过 .env 或 docker-compose 注入）
ENV PYTHONUNBUFFERED=1

# 健康检查 — FastAPI 健康端点
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:8000/api/v1/health/ready || exit 1

EXPOSE 8000

USER appuser

# The image ships no database. The entrypoint generates the deterministic
# SYNTHETIC dataset on first start; nothing is downloaded and no real data is
# present in the image or its layers.
COPY --chown=appuser:appuser docker-entrypoint.sh /app/docker-entrypoint.sh
RUN chmod +x /app/docker-entrypoint.sh

ENTRYPOINT ["/app/docker-entrypoint.sh"]
CMD ["uvicorn", "server.main:app", "--host", "0.0.0.0", "--port", "8000"]
