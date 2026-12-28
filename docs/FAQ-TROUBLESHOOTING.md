# 故障排查手册 (FAQ)

> **版本**: 3.4.5（已发布 Release `v3.4.5`；上一正式 Release 为 `v3.4.4`）
> **最后更新**: 2026-12-29
> **适用场景**: 本地合成演示与自托管部署的故障排查。标准本地演示需要 Python 3.11+、Docker Engine 与 Docker Compose v2.24+；先运行 `python scripts/setup_full_env.py` 生成本地 `.env.full`，再用 `python scripts/compose_standard.py --project-name gaobao-demo up --build -d` 启动（MySQL / Redis / Java Gateway / Catalog / FastAPI / Vue / 质检 Worker），**无需 LLM Key**。无密钥时普通咨询使用确定性模板并显式降级。轻量 SQLite 开发演示使用 `data/demo.db`。
> `LLM_API_KEY` / `RESEARCH_LLM_API_KEY` 仅在显式启用可选模型或受控研究时配置；默认合成演示不需要。
> `docker-compose.prod.yml`、`scripts/setup_ssl.sh`、`scripts/backup_db.sh` 属于历史/兼容的 TLS 或 SQLite 辅助脚本，不是标准本地演示拓扑。
> 本项目默认合成数据、RAG 默认启用（随仓原创合成语料），不构成生产 SLA 或真实志愿决策依据。

---

## 📋 目录

1. [启动问题](#1-启动问题)
2. [数据库问题](#2-数据库问题)
3. [LLM API 问题](#3-llm-api-问题)
4. [性能问题](#4-性能问题)
5. [监控告警](#5-监控告警)
6. [前端问题](#6-前端问题)
7. [SSL/HTTPS 问题](#7-sslhttps-问题)
8. [备份恢复](#8-备份恢复)
9. [紧急回滚](#9-紧急回滚)

---

## 1. 启动问题

### Q1.1: Docker 容器启动失败

**症状**：
```bash
python scripts/compose_standard.py --project-name gaobao-demo up -d
# ERROR: for api: Container exited with code 1
```

**诊断步骤**：

1. 查看日志：
```bash
python scripts/compose_standard.py --project-name gaobao-demo logs api --tail 50
```

2. 检查常见错误：

**错误 A**: 缺少本地标准环境文件
```
Run python scripts/setup_full_env.py first.
```
**解决**：
```bash
GAOBAO_ADMIN_PASSWORD='choose-a-strong-password' python scripts/setup_full_env.py
python scripts/compose_standard.py --project-name gaobao-demo up --build -d
```
标准合成演示不需要 `LLM_API_KEY`。仅在按 README 显式启用可选真实模型开发模式时才配置模型密钥。

**错误 B**: 端口被占用
```
OSError: [Errno 98] Address already in use
```
**解决**：
```bash
# 查找占用端口的进程
sudo lsof -i :80
sudo kill <PID>

# 或为标准 Compose 显式换 Nginx 端口
GAOBAO_HTTP_PORT=18080 python scripts/compose_standard.py \
  --project-name gaobao-demo up -d
```

**错误 C**: SQLite 轻量演示的数据文件权限问题
```
PermissionError: [Errno 13] Permission denied: '/app/data/demo.db'
```
**解决**：标准 Compose 使用 MySQL 命名卷，不应出现该路径错误。若运行轻量 SQLite 演示，可修正 `data/` 权限或重建本地合成数据：
```bash
python -m scripts.seed_demo_data --db data/demo.db --reset
```

---

### Q1.2: Nginx 启动失败

**症状**：
```bash
python scripts/compose_standard.py --project-name gaobao-demo logs nginx
# nginx: [emerg] bind() to 0.0.0.0:80 failed (98: Address already in use)
```

**解决**：
```bash
# 停止占用 80 端口的服务
sudo systemctl stop apache2  # 如果有 Apache
sudo fuser -k 80/tcp

# 或显式换端口后再启动/重启标准 Compose
GAOBAO_HTTP_PORT=18080 python scripts/compose_standard.py \
  --project-name gaobao-demo up -d nginx
```

---

### Q1.3: 健康检查失败

**症状**：
```bash
curl -fsS http://localhost/api/v1/health
# curl: (7) Failed to connect to localhost port 80
```

**诊断**：

1. 检查容器状态（标准 Java overlay 只暴露 Nginx 的宿主机端口）：
```bash
python scripts/compose_standard.py --project-name gaobao-demo ps
# 如果状态异常，查看 API 日志
python scripts/compose_standard.py --project-name gaobao-demo logs api --tail 100
```

2. 检查依赖服务：
```bash
# Redis
python scripts/compose_standard.py --project-name gaobao-demo exec redis redis-cli ping

# 数据库 readiness 与 MySQL ping
curl -fsS http://localhost/api/v1/health/ready
python scripts/compose_standard.py --project-name gaobao-demo exec mysql \
  sh -c 'mysqladmin ping -h 127.0.0.1 -uroot -p"$MYSQL_ROOT_PASSWORD" --silent'
```

---

## 2. 数据库问题

### Q2.1: 数据库连接超时

**症状**：
```
sqlalchemy.exc.OperationalError: database is locked
```

**原因**：标准本地演示使用 MySQL 8.4；出现 `database is locked` 通常说明你在使用轻量 SQLite 演示（`data/demo.db`），且 WAL 模式未启用或本地并发过高。标准演示的连接问题应检查 MySQL / Redis 容器健康状态与 `.env.full`。

**解决**：

1. 标准演示确认数据库与 API readiness：
```bash
python scripts/compose_standard.py --project-name gaobao-demo ps
curl -fsS http://localhost/api/v1/health/ready
```

2. 轻量 SQLite 演示检查并启用 WAL（本地运行 API 时）：
```bash
python -c "
from db.database import engine
from sqlalchemy import text
with engine.connect() as conn:
    print('Journal mode:', conn.execute(text('PRAGMA journal_mode')).scalar())
    conn.execute(text('PRAGMA journal_mode=WAL'))
    conn.commit()
"
```

3. 降低本地 SQLite 演示并发，或按 README 切换到标准 MySQL 演示。

---

### Q2.2: 数据库文件损坏

**症状**：
```
sqlite3.DatabaseError: database disk image is malformed
```

该错误仅适用于轻量 SQLite 开发演示 `data/demo.db`；标准本地演示使用 MySQL 8.4 命名卷。

**解决**：

1. 停止使用该文件的服务，然后重新生成合成数据（会清空本地演示数据）：
```bash
python -m scripts.seed_demo_data --db data/demo.db --reset
```

2. 若确有本地备份，先停止服务再恢复对应文件；`scripts/backup_db.sh` 是历史 SQLite 辅助脚本，固定面向 `data/gaokao.db`，不适用于标准 MySQL 卷。

3. 标准 MySQL 演示按 MySQL 备份/恢复流程处理命名卷，不要用 SQLite 文件覆盖 MySQL 卷。

---

### Q2.3: 查询速度慢

**症状**：API 响应时间 > 5 秒

**诊断**：

1. 标准 MySQL 演示：检查 API / MySQL 日志，并对目标查询执行 `EXPLAIN`；不要对 MySQL 执行 SQLite `PRAGMA`。
```bash
python scripts/compose_standard.py --project-name gaobao-demo logs api --tail 100
```

2. 轻量 SQLite 演示（`data/demo.db`）可启用查询分析：
```bash
python -c "
from db.database import engine
from sqlalchemy import text
with engine.connect() as conn:
    conn.execute(text('PRAGMA analysis_limit=1000'))
    conn.execute(text('ANALYZE'))
"
```

3. Schema 与索引由 `db/models.py` 和 `migrations/versions/`（单一 Alembic owner）维护；不要在生产/共享库手工建索引。SQL 访问仍使用活动的 `legacy/gaokao_data.py` 适配层与 `db/crud.py`。

---

## 3. LLM API 问题

> 默认合成演示无需 LLM Key，无密钥时普通咨询走确定性模板并显式降级。本章仅适用于按 README 显式启用可选真实模型 / 受控研究的部署。

### Q3.1: LLM API 调用失败

**症状**：
```
openai.APIError: Connection error
```

**诊断**：

1. 检查仅在可选模型模式中显式配置的 API Key：
```bash
echo "$LLM_API_KEY" | wc -c
# 应该 > 20 字符；默认合成演示为 0 是预期行为
```

2. 测试连通性：
```bash
curl -X POST https://api.deepseek.com/v1/chat/completions \
  -H "Authorization: Bearer $LLM_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "model": "deepseek-chat",
    "messages": [{"role": "user", "content": "test"}],
    "max_tokens": 10
  }'
```

3. 检查配额：
```bash
# DeepSeek Dashboard: https://platform.deepseek.com/usage
```

**解决**：

- API Key 过期：重新生成并在可选模型模式的环境中更新（不要把 Key 写入仓库、日志、截图或 URL）
- 配额耗尽：充值或切换到备用提供商
- 网络问题：检查防火墙/代理设置
- 若只是本地合成演示无法回答：这是无密钥时的预期确定性降级，不是启动故障

---

### Q3.2: LLM 响应延迟高

**症状**：P95 延迟 > 5 秒

**优化方案**：

1. 启用 RAG 缓存：
```bash
# 检查 Redis 是否运行
python scripts/compose_standard.py --project-name gaobao-demo exec redis redis-cli ping

# 查看缓存命中率
python scripts/compose_standard.py --project-name gaobao-demo exec api python -c "
from server.services.rag_cache import get_rag_cache
cache = get_rag_cache()
print(cache.get_stats())
"
```

2. 调整可选模型参数（`config/llm_providers.yaml`）：
```yaml
temperature: 0.7  # 降低到 0.5-0.7
max_tokens: 512   # 减少到 256-512
```

3. 显式切换到配置中的更快的模型或 provider，并重启对应服务；不要依赖未验证的模型名替换。

---

## 4. 性能问题

### Q4.1: 内存使用过高

**症状**：Grafana 显示内存 > 90%

**诊断**：

1. 检查内存泄漏：
```bash
python scripts/compose_standard.py --project-name gaobao-demo stats
# 观察 api / worker 的 RES 内存是否持续增长
```

2. 查看 Python 对象：
```bash
python scripts/compose_standard.py --project-name gaobao-demo exec api python -c "
import tracemalloc
tracemalloc.start()
# ... 执行一些操作 ...
snapshot = tracemalloc.take_snapshot()
top_stats = snapshot.statistics('lineno')
for stat in top_stats[:10]:
    print(stat)
"
```

**解决**：

1. 重启服务（临时）：
```bash
python scripts/compose_standard.py --project-name gaobao-demo restart api
```

2. 本地部署可设置容器内存限制；标准 Compose 不是生产容量/SLA 承诺。

3. 优化向量索引加载：
```python
# server/services/vector_index.py
# 使用 mmap 而非全部加载到内存
self._index = faiss.read_index(self.index_path, faiss.IO_FLAG_MMAP)
```

---

### Q4.2: CPU 使用率 100%

**症状**：服务器负载过高

**诊断**：

1. 查看热点函数：
```bash
docker exec -it gaokao-api-prod py-spy top -p 1
```

2. 检查并发请求数：
```bash
docker logs gaokao-api-prod | grep "POST /api/v1/chat" | wc -l
```

**解决**：

1. 限流：
```bash
# 已在 middleware/ratelimit.py 中实现
# 调整速率限制
RATE_LIMIT_PER_MINUTE = 30  # 降低到 20
```

2. 水平扩展：
```bash
# 启动多个实例
docker compose up -d --scale api=3
```

---

## 5. 监控告警

### Q5.1: Prometheus 无法抓取指标

**症状**：Prometheus Targets 页面显示 "DOWN"

**诊断**：

1. 检查 /metrics 端点：
```bash
curl http://localhost:8000/metrics
# 应该返回 Prometheus 格式的指标
```

2. 检查 Prometheus 配置：
```bash
docker exec -it gaokao-prometheus cat /etc/prometheus/prometheus.yml
```

**解决**：

1. 重启 Prometheus：
```bash
docker compose restart prometheus
```

2. 重载配置：
```bash
curl -X POST http://localhost:9090/-/reload
```

---

### Q5.2: Grafana 仪表板无数据

**症状**：图表显示 "No data"

**诊断**：

1. 检查数据源：
```bash
# Grafana UI → Configuration → Data Sources
# 点击 "Test" 按钮
```

2. 检查时间范围：
```bash
# 确保时间范围包含最近的数据
# 右上角选择 "Last 1 hour"
```

**解决**：

1. 重新导入仪表板：
```bash
# Grafana UI → Dashboards → Import
# 上传 monitoring/grafana/dashboards/api-performance.json
```

2. 修复数据源 UID：
```yaml
# monitoring/grafana/datasources/datasources.yml
datasources:
  - name: Prometheus
    uid: prometheus  # 确保 UID 一致
```

---

### Q5.3: 告警未触发

**症状**：服务宕机但未收到告警

**诊断**：

1. 检查 Alertmanager 状态：
```bash
curl http://localhost:9093/-/healthy
```

2. 查看告警规则：
```bash
curl http://localhost:9090/api/v1/rules | jq '.data.groups[].rules[] | select(.state=="firing")'
```

3. 测试通知渠道：
```bash
# Slack
curl -X POST $SLACK_WEBHOOK_URL \
  -H "Content-Type: application/json" \
  -d '{"text": "Test alert"}'

# Email
echo "Test" | mail -s "Test" admin@example.com
```

**解决**：

1. 检查告警规则语法：
```bash
docker exec -it gaokao-prometheus promtool rules check /etc/prometheus/rules/alerts.yml
```

2. 重新加载规则：
```bash
curl -X POST http://localhost:9090/-/reload
```

---

## 6. 前端问题

### Q6.1: 白屏或加载失败

**症状**：访问网站显示空白页

**诊断**：

1. 检查浏览器控制台：
```javascript
// F12 → Console
// 查看 JavaScript 错误
```

2. 检查网络请求：
```javascript
// F12 → Network
// 查看是否有 404/500 错误
```

**解决**：

1. 清除缓存：
```bash
# 硬刷新: Ctrl+Shift+R (Windows/Linux) 或 Cmd+Shift+R (Mac)
```

2. 重建前端：
```bash
cd frontend
npm run build
docker compose restart nginx
```

---

### Q6.2: SSE 连接断开

**症状**：聊天过程中断

**诊断**：

1. 检查 Nginx 配置：
```nginx
# nginx.conf
proxy_buffering off;  # 必须关闭
proxy_cache off;      # 必须关闭
```

2. 检查超时设置：
```nginx
proxy_read_timeout 300s;  # 增加到 5 分钟
```

**解决**：

1. 更新 Nginx 配置后重启：
```bash
docker compose restart nginx
```

2. 前端 SSE 流处理在 `frontend/src/api/client.js` 与 `frontend/src/stores/chat.js`；后端包含心跳、断线清理与单进程连接上限（见 `docs/governance/remaining-engineering-risks.md` T-13）。

---

## 7. SSL/HTTPS 问题

### Q7.1: 证书过期

**症状**：浏览器显示 "您的连接不是私密连接"

**诊断**：

1. 检查证书有效期：
```bash
echo | openssl s_client -connect gaokao.example.com:443 2>/dev/null | openssl x509 -noout -dates
```

2. 检查自动续期 cron：
```bash
crontab -l | grep certbot
```

**解决**：

1. 手动续期：
```bash
./scripts/setup_ssl.sh gaokao.example.com admin@example.com
```

2. 强制续期：
```bash
certbot renew --force-renewal
docker compose restart nginx
```

---

### Q7.2: HTTP 不重定向到 HTTPS

**症状**：访问 http:// 不跳转到 https://

**诊断**：

1. 检查 Nginx 配置：
```nginx
# nginx.conf 应该有 80 → 443 重定向
server {
    listen 80;
    return 301 https://$host$request_uri;
}
```

**解决**：

```bash
docker compose restart nginx
```

---

## 8. 备份恢复

### Q8.1: 备份失败

**症状**：`backups/` 目录为空

**诊断**：

1. 检查备份脚本权限：
```bash
ls -lh scripts/backup_db.sh
# 应该是 -rwxr-xr-x
```

2. 手动执行备份：
```bash
./scripts/backup_db.sh
# 查看错误信息
```

**解决**：

1. 修复权限：
```bash
chmod +x scripts/backup_db.sh
```

2. 检查磁盘空间：
```bash
df -h backups/
# 确保有足够空间
```

---

### Q8.2: 恢复备份后数据丢失

**症状**：恢复备份后发现部分数据缺失

**原因**：备份时服务仍在写入。

**预防**：

1. 备份前停止服务：
```bash
docker compose down
./scripts/backup_db.sh
docker compose up -d
```

2. 或针对 SQLite 合成演示库（`data/demo.db`）执行在线备份 / 重新生成：
```bash
python -m scripts.seed_demo_data --db data/demo.db --reset
```
MySQL 备份与恢复流程见 [`docs/mysql-backup-restore.md`](mysql-backup-restore.md)。

---

## 9. 紧急回滚

### Q9.1: 新版本有严重 Bug

**症状**：上线后发现功能异常

**标准本地合成 Compose 演示回滚**：使用已验证的 tag 或完整 SHA，保留同一
Compose 项目名与命名数据卷。不要猜测 `HEAD~1`，不要运行 `down --volumes`，
也不要把数据库备份当作代码回滚步骤。

```bash
# 当前演示从独立项目名启动；先停服务但保留 MySQL/Redis 数据卷
PROJECT=gaobao-demo
python scripts/compose_standard.py --project-name "$PROJECT" down

# 检出经确认的已知良好版本到独立 worktree，不改写当前工作区
git worktree add ../gaobao-rollback <known-good-tag-or-full-sha>
install -m 600 .env.full ../gaobao-rollback/.env.full
cd ../gaobao-rollback

# 使用同一 Compose project 名重建代码并复用同一卷；端口占用时显式换端口
GAOBAO_HTTP_PORT=18080 python scripts/compose_standard.py \
  --project-name "$PROJECT" up --build -d
curl -fsS http://127.0.0.1:18080/api/v1/health/ready
```

若数据库 schema 已发生不兼容变化，先按受控部署流程使用已验证的备份/恢复
方案；不要自动覆盖数据卷。上述过程只说明本地合成演示的版本回退，不是工业
部署的故障恢复或生产回滚授权。工业候选配置须遵守
[发布与部署合同](architecture/industrial-release-contract.md)。

---

### Q9.2: 数据库损坏且无备份

**症状**：本地演示数据库损坏且无可用备份

**处理原则**：本仓默认数据为合成演示数据，不含真实抓取或第三方再分发源。不要运行未授权的第三方抓取脚本重建数据。

```bash
# 本地 SQLite 合成演示库重建
python -m scripts.seed_demo_data --db data/demo.db --reset
```

生产/MySQL 备份与恢复见 [`docs/mysql-backup-restore.md`](mysql-backup-restore.md)；真实数据须由运维方按已授权来源重新导入并经 Java 审核发布流程写入。

---

## 📞 问题反馈

请勿在公开 Issue 中提交漏洞细节、密钥或真实个人数据（安全漏洞请按 [`SECURITY.md`](../SECURITY.md) 私密上报）：

- **GitHub Issues**: <https://github.com/Xander-Xai/Gaobao-Advisor/issues>

**提单时建议提供**：
1. 脱敏后的错误日志（切勿粘贴 token / API key / 学生信息）
2. 系统与运行版本（Python 3.11+、Node 20、Docker Compose v2）
3. 最小复现步骤与对应 commit SHA

---

**最后更新**: 2026-12-29（`v3.4.5` 维护与供应链加固同步；生产状态仍为 **HOLD**）
