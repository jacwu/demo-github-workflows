# Lab: Zero-Touch CI/CD

零侵入式 CI/CD 实验：业务仓库无需添加任何 workflow 文件，通过 Tag 驱动的链式触发实现完整 CI/CD 流程。

## 📋 实验目标

- 理解零侵入式 CI/CD 架构
- 掌握 GitHub Organization Webhook 配置
- 学习使用本地 Python 服务作为 Webhook 中转
- 实现 Tag 驱动的链式 Pipeline

## 🏗️ 架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│  开发者: git push origin main                                        │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  GitHub Organization Webhook → Local Python Service (+ ngrok)       │
│  事件: push to main                                                  │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  webhook-relay/relay.yml (路由中心)                                  │
│  路由: push → build.yml                                             │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Stage 1: BUILD (build.yml)                                         │
│  ├── Checkout & Build                                               │
│  └── 🏷️ 成功后创建 tag: test-{timestamp}-{sha}                      │
└──────────────────────────┬──────────────────────────────────────────┘
                           │ tag 触发 webhook
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Stage 2: TEST (test.yml)                                           │
│  ├── Run tests                                                      │
│  └── 🏷️ 成功后创建 tag: deploy-{timestamp}-{sha}                    │
└──────────────────────────┬──────────────────────────────────────────┘
                           │ tag 触发 webhook
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Stage 3: DEPLOY (deploy.yml)                                       │
│  └── Deploy to production                                           │
└─────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
                    🎉 Pipeline Complete!
```

## 📁 目录结构

```
zero-touch-cicd/
├── README.md                # 本文档
├── cicd-workflows/          # → 部署到 cicd-workflows 仓库
│   ├── build.yml            # Stage 1: 构建
│   ├── test.yml             # Stage 2: 测试
│   └── deploy.yml           # Stage 3: 部署
├── webhook-relay/           # → 部署到 webhook-relay 仓库
│   └── relay.yml            # 事件路由中心
├── local-webhook/           # → 本地运行的 Webhook 服务
│   ├── webhook_server.py    # Flask 服务代码
│   ├── requirements.txt     # Python 依赖
│   ├── .env.example         # 环境变量模板
│   └── README.md            # 本地部署详细文档
└── azure-function/          # → (备选) 部署到 Azure Functions
    ├── function_app.py      # Webhook 处理函数
    ├── host.json            # 主机配置
    ├── requirements.txt     # Python 依赖
    ├── local.settings.json  # 本地测试配置
    └── README.md            # Azure 部署详细文档
```

---

## 🚀 实验步骤

### 前置条件

- GitHub 账号
- 已安装工具：
  - [GitHub CLI](https://cli.github.com/) (`gh`)
  - [ngrok](https://ngrok.com/download)（用于将本地服务暴露到公网）
  - Python 3.9+

---

### Step 1: 创建 GitHub Personal Access Token (PAT)

1. 访问 GitHub: **Settings** → **Developer settings** → **Personal access tokens** → **Tokens (classic)**

2. 点击 **Generate new token (classic)**

3. 配置 Token:
   - **Note**: `zero-touch-cicd`
   - **Expiration**: 90 days（或根据需要）
   - **Scopes** 勾选:
     - ✅ `repo` (Full control of private repositories)
     - ✅ `workflow` (Update GitHub Action workflows)

4. 点击 **Generate token**

5. **⚠️ 立即复制并保存 Token**（格式: `ghp_xxxxxxxxxxxx`），页面刷新后将无法再查看

---

### Step 2: 创建 GitHub 仓库

打开终端，执行以下命令：

```bash
# 登录 GitHub CLI（如果尚未登录）
gh auth login

# 创建 cicd-workflows 仓库（存放 CI/CD workflow 文件）
gh repo create cicd-workflows --public --description "Centralized CI/CD workflows"

# 创建 webhook-relay 仓库（存放路由 workflow）
gh repo create webhook-relay --public --description "Webhook relay for zero-touch CI/CD"

# 创建 demo-app 仓库（业务仓库，不需要任何 workflow 文件）
gh repo create demo-app --public --description "Demo application"
```

---

### Step 3: 配置 GitHub Repository Secrets

需要在 `cicd-workflows` 和 `webhook-relay` 两个仓库都配置 `PAT_TOKEN`：

#### 方法 A: 使用 GitHub CLI

```bash
# 为 cicd-workflows 仓库添加 secret
gh secret set PAT_TOKEN --repo <your-username>/cicd-workflows

# 为 webhook-relay 仓库添加 secret
gh secret set PAT_TOKEN --repo <your-username>/webhook-relay
```

执行后会提示输入 Token 值，粘贴 Step 1 中创建的 PAT。

#### 方法 B: 使用 GitHub 网页

1. 打开仓库 → **Settings** → **Secrets and variables** → **Actions**
2. 点击 **New repository secret**
3. Name: `PAT_TOKEN`
4. Secret: 粘贴 Step 1 中的 PAT
5. 点击 **Add secret**

对两个仓库都执行此操作。

---

### Step 4: 部署 Workflow 文件

#### 4.1 部署 cicd-workflows 仓库

```bash
# 克隆仓库
gh repo clone <your-username>/cicd-workflows
cd cicd-workflows

# 创建 workflows 目录
mkdir -p .github/workflows

# 复制 workflow 文件（从本实验目录）
# 假设本实验文件在 ~/zero-touch-cicd/
cp ~/zero-touch-cicd/cicd-workflows/*.yml .github/workflows/

# 提交并推送
git add .
git commit -m "Add CI/CD workflows"
git push origin main

cd ..
```

#### 4.2 部署 webhook-relay 仓库

```bash
# 克隆仓库
gh repo clone <your-username>/webhook-relay
cd webhook-relay

# 创建 workflows 目录
mkdir -p .github/workflows

# 复制 relay workflow
cp ~/zero-touch-cicd/webhook-relay/relay.yml .github/workflows/

# 提交并推送
git add .
git commit -m "Add relay workflow"
git push origin main

cd ..
```

---

### Step 5: 启动本地 Webhook 服务

#### 5.1 安装依赖

```bash
# 进入 local-webhook 目录
cd ~/zero-touch-cicd/local-webhook

# 安装 Python 依赖
pip install -r requirements.txt
```

#### 5.2 配置环境变量

```bash
# 复制环境变量模板
cp .env.example .env

# 编辑 .env 文件，填入你的配置
```

编辑 `.env` 文件：

```bash
# GitHub Personal Access Token（需要 repo 和 workflow 权限）
PAT_TOKEN=ghp_xxxxxxxxxxxx

# GitHub 用户名或组织名
GITHUB_ORG=your-username

# Webhook Secret（可选，但推荐配置）
WEBHOOK_SECRET=my-secret-123

# 服务配置
PORT=5000
DEBUG=false
```

#### 5.3 启动服务

```bash
python webhook_server.py
```

应该看到输出：
```
🚀 Starting webhook server on port 5000
📍 Webhook URL: http://localhost:5000/api/github-webhook
```

#### 5.4 使用 ngrok 暴露到公网

打开新的终端窗口：

```bash
ngrok http 5000
```

ngrok 会提供一个公网 URL，例如：
```
Forwarding  https://abc123.ngrok.io -> http://localhost:5000
```

记录这个 URL，后续配置 Webhook 时会用到：
```
Webhook URL: https://abc123.ngrok.io/api/github-webhook
```

> ⚠️ **注意**: ngrok 免费版在每次重启后 URL 会变化，需要重新配置 Webhook

---

### Step 6: 配置 GitHub Webhook

#### 方法 A: 组织级 Webhook（推荐，覆盖所有仓库）

1. 访问你的 GitHub Organization: `https://github.com/organizations/<org>/settings/hooks`
2. 点击 **Add webhook**
3. 配置:
   - **Payload URL**: `https://<ngrok-url>/api/github-webhook`
   - **Content type**: `application/json`
   - **Secret**: 与 `.env` 中设置的 `WEBHOOK_SECRET` 相同（如设置了的话）
   - **Which events**: 选择 **Let me select individual events**
     - ✅ Pushes
     - ✅ Branch or tag creation
4. 点击 **Add webhook**

#### 方法 B: 仓库级 Webhook（仅测试单个仓库）

1. 访问仓库: `https://github.com/<username>/demo-app/settings/hooks`
2. 点击 **Add webhook**
3. 配置同上

---

### Step 7: 初始化业务仓库

```bash
# 克隆 demo-app 仓库
gh repo clone <your-username>/demo-app
cd demo-app

# 添加一些内容
echo "# Demo App" > README.md
echo "This is a demo application for zero-touch CI/CD." >> README.md

# 创建一个简单的应用文件
cat > app.py << 'EOF'
def main():
    print("Hello, Zero-Touch CI/CD!")

if __name__ == "__main__":
    main()
EOF

# 提交并推送
git add .
git commit -m "Initial commit"
git push origin main
```

---

### Step 8: 触发 Pipeline 并验证

#### 8.1 触发 Pipeline

```bash
# 在 demo-app 目录中
echo "# Update $(date)" >> README.md
git add .
git commit -m "Trigger pipeline"
git push origin main
```

#### 8.2 观察执行流程

1. 打开 **webhook-relay** 仓库的 Actions 页面:
   `https://github.com/<username>/webhook-relay/actions`
   - 应该看到 `Webhook Relay` workflow 正在运行

2. 打开 **cicd-workflows** 仓库的 Actions 页面:
   `https://github.com/<username>/cicd-workflows/actions`
   - 应该看到 `Build Pipeline` → `Test Pipeline` → `Deploy Pipeline` 依次执行

3. 查看 **demo-app** 仓库的 Tags:
   `https://github.com/<username>/demo-app/tags`
   - 应该看到自动创建的 `test-*` 和 `deploy-*` tags

#### 8.3 完整执行流程

```
1️⃣ Push to demo-app/main
   ↓
2️⃣ GitHub Webhook → Local Python Service (via ngrok)
   ↓
3️⃣ relay.yml 收到 push 事件，触发 build.yml
   ↓
4️⃣ build.yml 执行构建，成功后创建 test-xxx tag
   ↓
5️⃣ GitHub Webhook → Local Python Service (tag 创建事件)
   ↓
6️⃣ relay.yml 收到 tag 事件，触发 test.yml
   ↓
7️⃣ test.yml 执行测试，成功后创建 deploy-xxx tag
   ↓
8️⃣ GitHub Webhook → Local Python Service
   ↓
9️⃣ relay.yml 收到 tag 事件，触发 deploy.yml
   ↓
🔟 deploy.yml 执行部署
   ↓
🎉 Pipeline Complete!
```

---

## 🔧 故障排除

### 问题 1: Webhook 没有触发

**检查步骤**:
1. 查看 Webhook 日志: GitHub Repo/Org Settings → Webhooks → Recent Deliveries
2. 确认 Payload URL 正确
3. 确认选择了正确的事件 (Pushes, Branch or tag creation)

### 问题 2: Webhook 服务返回 401

**原因**: Webhook Secret 不匹配

**解决**: 确保 GitHub Webhook 的 Secret 与 `.env` 文件中的 `WEBHOOK_SECRET` 一致

### 问题 3: workflow_dispatch 失败

**检查步骤**:
1. 确认 `PAT_TOKEN` 有 `repo` 和 `workflow` 权限
2. 确认 `GITHUB_ORG` 环境变量设置正确
3. 查看本地服务的控制台日志

### 问题 4: Tag 没有创建

**检查步骤**:
1. 查看 build.yml/test.yml 的执行日志
2. 确认 `PAT_TOKEN` secret 配置正确

---

## 📊 路由规则总结

| 触发条件 | 路由到 | 说明 |
|---------|--------|------|
| Push to main/master | build.yml | 开始 Pipeline |
| test-* tag 创建 | test.yml | Build 成功后自动触发 |
| deploy-* tag 创建 | deploy.yml | Test 成功后自动触发 |

---

## 🧹 清理资源

```bash
# 停止本地服务（Ctrl+C）

# 停止 ngrok（Ctrl+C）

# 删除 GitHub 仓库（可选）
gh repo delete <your-username>/cicd-workflows --yes
gh repo delete <your-username>/webhook-relay --yes
gh repo delete <your-username>/demo-app --yes

# 删除 PAT（可选）
# GitHub Settings → Developer settings → Personal access tokens → 删除对应 token
```


