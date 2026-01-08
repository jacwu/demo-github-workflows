# 本地 Python Webhook 服务

将 GitHub Organization Webhook 转发到 `relay.yml`，实现 Zero-Touch CI/CD。

## 📁 文件结构

```
local-webhook/
├── webhook_server.py   # 主服务代码（Flask）
├── requirements.txt    # Python 依赖
├── .env.example        # 环境变量模板
└── README.md           # 本文档
```

## 🚀 快速开始

### 1. 安装依赖

```bash
cd local-webhook
pip install -r requirements.txt
```

### 2. 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，填入你的配置
```

环境变量说明：

| 变量 | 必需 | 说明 |
|------|------|------|
| `PAT_TOKEN` | ✅ | GitHub Personal Access Token（需要 `repo` 和 `workflow` 权限） |
| `GITHUB_ORG` | ✅ | GitHub 组织名或用户名 |
| `WEBHOOK_SECRET` | ❌ | Webhook Secret（用于验证请求，推荐配置） |
| `PORT` | ❌ | 服务端口（默认 5000） |
| `DEBUG` | ❌ | 调试模式（默认 false） |

### 3. 启动服务

```bash
python webhook_server.py
```

服务将在 `http://localhost:5000` 启动。

### 4. 暴露到公网

由于 GitHub Webhook 需要能够访问到你的服务，你需要将本地服务暴露到公网。推荐使用以下工具：

#### 方式一：使用 ngrok（推荐）

```bash
# 安装 ngrok: https://ngrok.com/download
ngrok http 5000
```

ngrok 会提供一个公网 URL，例如：`https://abc123.ngrok.io`

#### 方式二：使用 cloudflared

```bash
# 安装 cloudflared: https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/
cloudflared tunnel --url http://localhost:5000
```

#### 方式三：使用 localtunnel

```bash
# 安装
npm install -g localtunnel

# 运行
lt --port 5000
```

### 5. 配置 GitHub Webhook

1. 进入 GitHub 组织设置：**Settings** → **Webhooks** → **Add webhook**

2. 配置 Webhook：
   - **Payload URL**: `https://<your-tunnel-url>/api/github-webhook`
   - **Content type**: `application/json`
   - **Secret**: 与 `.env` 中的 `WEBHOOK_SECRET` 一致
   - **Events**: 选择 `Let me select individual events`，勾选：
     - ✅ Pushes
     - ✅ Branch or tag creation

3. 点击 **Add webhook**

## 📍 API 端点

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/github-webhook` | POST | 接收 GitHub Webhook |
| `/health` | GET | 健康检查 |

## 🔧 本地测试

### 测试健康检查

```bash
curl http://localhost:5000/health
```

### 模拟 Ping 事件

```bash
curl -X POST http://localhost:5000/api/github-webhook \
  -H "Content-Type: application/json" \
  -H "X-GitHub-Event: ping" \
  -d '{"zen": "test"}'
```

### 模拟 Push 事件

```bash
curl -X POST http://localhost:5000/api/github-webhook \
  -H "Content-Type: application/json" \
  -H "X-GitHub-Event: push" \
  -d '{
    "ref": "refs/heads/main",
    "after": "abc1234567890",
    "repository": {
      "full_name": "your-org/your-repo"
    },
    "sender": {
      "login": "test-user"
    }
  }'
```

## 🐳 Docker 部署（可选）

### Dockerfile

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY webhook_server.py .

EXPOSE 5000

CMD ["python", "webhook_server.py"]
```

### 构建和运行

```bash
# 构建镜像
docker build -t webhook-relay .

# 运行容器
docker run -d \
  -p 5000:5000 \
  -e PAT_TOKEN=your_token \
  -e GITHUB_ORG=your_org \
  -e WEBHOOK_SECRET=your_secret \
  --name webhook-relay \
  webhook-relay
```

## 📝 日志示例

```
2024-01-08 10:00:00 - INFO - 🚀 Starting webhook server on port 5000
2024-01-08 10:00:00 - INFO - 📍 Webhook URL: http://localhost:5000/api/github-webhook
2024-01-08 10:01:23 - INFO - 📬 Received GitHub webhook request
2024-01-08 10:01:23 - INFO - 📋 Event type: push
2024-01-08 10:01:23 - INFO - 📤 Push to main (abc1234)
2024-01-08 10:01:23 - INFO - 🎯 Triggering relay: push → main
2024-01-08 10:01:24 - INFO - ✅ Relay triggered successfully!
```

## ⚠️ 注意事项

1. **安全性**：
   - 生产环境务必配置 `WEBHOOK_SECRET`
   - 不要将 `.env` 文件提交到 Git

2. **网络**：
   - 确保隧道服务稳定运行
   - ngrok 免费版在重启后 URL 会变化，需重新配置 Webhook

3. **调试**：
   - 设置 `DEBUG=true` 开启 Flask 调试模式
   - 查看日志排查问题

## 🔗 相关链接

- [ngrok 官网](https://ngrok.com/)
- [GitHub Webhooks 文档](https://docs.github.com/en/webhooks)
- [Flask 文档](https://flask.palletsprojects.com/)
