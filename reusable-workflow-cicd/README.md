# Lab: Reusable Workflow CI/CD

可复用工作流 CI/CD 实验：业务仓库添加简单的 caller workflow，调用外部仓库的可复用 workflow，通过 Tag 驱动的链式触发实现完整 CI/CD 流程。

## 📋 实验目标

- 理解 GitHub Reusable Workflows 机制
- 掌握 Caller Workflow 与 Reusable Workflow 的配置
- 实现 Tag 驱动的链式 Pipeline（纯 GitHub Actions，无需外部服务）

## 🏗️ 架构图

```
┌─────────────────────────────────────────────────────────────────────┐
│  开发者: git push origin main                                        │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  demo-app/.github/workflows/build.yml (Caller Workflow)             │
│  触发: push to main/master                                          │
│  调用: <orgname>/cicd-workflows/.github/workflows/build.yml@main    │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Stage 1: BUILD (cicd-workflows/build.yml - Reusable)               │
│  ├── Checkout & Build                                               │
│  └── 🏷️ 成功后创建 tag: test-{timestamp}-{sha}                      │
└──────────────────────────┬──────────────────────────────────────────┘
                           │ tag 自动触发 demo-app 的 test.yml
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  demo-app/.github/workflows/test.yml (Caller Workflow)              │
│  触发: push tags 'test-*'                                           │
│  调用: <orgname>/cicd-workflows/.github/workflows/test.yml@main     │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Stage 2: TEST (cicd-workflows/test.yml - Reusable)                 │
│  ├── Run tests                                                      │
│  └── 🏷️ 成功后创建 tag: deploy-{timestamp}-{sha}                    │
└──────────────────────────┬──────────────────────────────────────────┘
                           │ tag 自动触发 demo-app 的 deploy.yml
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  demo-app/.github/workflows/deploy.yml (Caller Workflow)            │
│  触发: push tags 'deploy-*'                                         │
│  调用: <orgname>/cicd-workflows/.github/workflows/deploy.yml@main   │
└──────────────────────────┬──────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Stage 3: DEPLOY (cicd-workflows/deploy.yml - Reusable)             │
│  └── Deploy to production                                           │
└─────────────────────────────────────────────────────────────────────┘
                           │
                           ▼
                    🎉 Pipeline Complete!
```

## 🆚 与 Zero-Touch 的区别

| 特性 | Zero-Touch CI/CD | Reusable Workflow CI/CD |
|------|------------------|-------------------------|
| 业务仓库 workflow | ❌ 无需任何文件 | ✅ 需要 caller workflows |
| 外部服务依赖 | ✅ 需要 Webhook 服务 | ❌ 无需任何外部服务 |
| 触发方式 | Webhook → relay.yml | Tag → caller → reusable |
| 复杂度 | 更高（需要 relay + webhook） | 较低（纯 GitHub Actions） |
| 可见性 | Actions 在 webhook-relay 仓库 | Actions 在业务仓库可见 |
| 维护成本 | 需要维护 webhook 服务 | 只需维护 workflow 文件 |

## 📁 目录结构

```
reusable-workflow-cicd/
├── README.md                    # 本文档
├── demo-app-workflows/          # → 部署到 demo-app 仓库的 .github/workflows/
│   ├── build.yml                # Caller: push to main → build.yml
│   ├── test.yml                 # Caller: test-* tag → test.yml
│   └── deploy.yml               # Caller: deploy-* tag → deploy.yml
└── cicd-workflows/              # → 部署到 cicd-workflows 仓库
    ├── build.yml                # Reusable: 构建 workflow
    ├── test.yml                 # Reusable: 测试 workflow
    └── deploy.yml               # Reusable: 部署 workflow
```

## 🔧 Workflow 参数说明

### Reusable Workflow Inputs

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `repository` | string | ✅ | 源仓库 (org/repo 格式) |
| `ref` | string | ✅ | 分支或 tag 名称 |
| `sha` | string | ✅ | Commit SHA |

### Secrets

| Secret | 必填 | 说明 |
|--------|------|------|
| `PAT_TOKEN` | ✅ | GitHub Personal Access Token，用于跨仓库操作 |

### Caller Workflow 配置

Caller workflow 使用 `secrets: inherit` 自动传递所有 secrets 给 reusable workflow。

```yaml
jobs:
  build:
    uses: <orgname>/cicd-workflows/.github/workflows/build.yml@main
    with:
      repository: ${{ github.repository }}
      ref: ${{ github.ref_name }}
      sha: ${{ github.sha }}
    secrets: inherit
```

---

## 🚀 实验步骤

### 前置条件

- GitHub 账号
- 已安装工具：
  - [GitHub CLI](https://cli.github.com/) (`gh`)

---

### Step 1: 创建 GitHub Personal Access Token (PAT)

1. 访问 GitHub: **Settings** → **Developer settings** → **Personal access tokens** → **Tokens (classic)**

2. 点击 **Generate new token (classic)**

3. 配置 Token:
   - **Note**: `reusable-workflow-cicd`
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

# 创建 cicd-workflows 仓库（存放可复用 workflow 文件）
gh repo create cicd-workflows --public --description "Reusable CI/CD workflows"

# 创建 demo-app 仓库（业务仓库，包含 caller workflows）
gh repo create demo-app --public --description "Demo application with reusable workflows"
```

---

### Step 3: 配置 GitHub Repository Secrets

需要在 `demo-app` 仓库都配置 `PAT_TOKEN`：

```bash
# 为 demo-app 仓库添加 secret
gh secret set PAT_TOKEN --repo <orgname>/demo-app
```

执行后会提示输入 Token 值，粘贴 Step 1 中创建的 PAT。

---

### Step 3.5: 配置 cicd-workflows 仓库的 Actions 访问权限

在仓库 `<orgname>/cicd-workflows` 中配置 reusable workflows 的访问权限：

1. 打开 GitHub 网页 → 进入 `cicd-workflows` 仓库
2. 点击顶部的 **Settings**
3. 左侧选择 **Actions** → **General**
4. 往下拉到 **Access** 区域
5. 选择：**Accessible from repositories owned by '<orgname>' user**
   - 这表示：同一个用户名下的其他仓库可以访问这个仓库里的 actions 和 reusable workflows
6. 点击 **Save** 保存

---

### Step 4: 部署 Workflow 文件

#### 4.1 部署 cicd-workflows 仓库（可复用 workflows）

```bash
# 克隆仓库
gh repo clone <orgname>/cicd-workflows
cd cicd-workflows

# 创建 workflows 目录
mkdir -p .github/workflows

# 复制可复用 workflow 文件（从本实验目录）
# 假设本实验文件在 ~/reusable-workflow-cicd/
cp ~/reusable-workflow-cicd/cicd-workflows/*.yml .github/workflows/

# 提交并推送
git add .
git commit -m "Add reusable CI/CD workflows"
git push origin main

cd ..
```

#### 4.2 部署 demo-app 仓库（业务仓库 + caller workflows）

```bash
# 克隆仓库
gh repo clone <orgname>/demo-app
cd demo-app

# 创建 workflows 目录
mkdir -p .github/workflows

# 复制所有 caller workflows
cp ~/reusable-workflow-cicd/demo-app-workflows/*.yml .github/workflows/

# ⚠️ 重要：修改 workflow 文件中的 <orgname> 为你的实际用户名或组织名
# 例如：sed -i 's/<orgname>/jacwu/g' .github/workflows/*.yml
# 或手动编辑每个文件

# 添加一些业务代码
echo "# Demo App" > README.md
echo "This is a demo application using reusable workflows." >> README.md

cat > app.py << 'EOF'
def main():
    print("Hello, Reusable Workflow CI/CD!")

if __name__ == "__main__":
    main()
EOF

# 提交并推送
git add .
git commit -m "Initial commit with caller workflows"
git push origin main

cd ..
```

---

### Step 5: 触发 Pipeline 并验证

#### 5.1 触发 Pipeline（首次 push 会自动运行 build.yml）

```bash
# 在 demo-app 目录中
cd demo-app
echo "# Update $(date)" >> README.md
git add .
git commit -m "Trigger pipeline"
git push origin main
```

#### 5.2 观察执行流程

1. 打开 **demo-app** 仓库的 Actions 页面:
   `https://github.com/<orgname>/demo-app/actions`
   - 应该看到 `CI Pipeline` workflow 正在运行

2. Build 成功后会创建 `test-*` tag，自动触发 `Test Pipeline`

3. Test 成功后会创建 `deploy-*` tag，自动触发 `Deploy Pipeline`

4. 查看 **demo-app** 仓库的 Tags:
   `https://github.com/<orgname>/demo-app/tags`
   - 应该看到自动创建的 `test-*` 和 `deploy-*` tags

#### 5.3 完整执行流程

```
1️⃣ Push to demo-app/main
   ↓
2️⃣ demo-app/build.yml 自动触发
   ↓ (calls reusable workflow)
3️⃣ cicd-workflows/build.yml 执行构建
   ↓ (成功后创建 test-* tag)
4️⃣ demo-app/test.yml 被 tag 触发
   ↓ (calls reusable workflow)
5️⃣ cicd-workflows/test.yml 执行测试
   ↓ (成功后创建 deploy-* tag)
6️⃣ demo-app/deploy.yml 被 tag 触发
   ↓ (calls reusable workflow)
7️⃣ cicd-workflows/deploy.yml 执行部署
   ↓
🎉 Pipeline Complete!
```

---

## 🔧 故障排除

### 问题 1: Caller Workflow 找不到 Reusable Workflow

**原因**: 路径或权限问题

**检查步骤**:
1. 确认 cicd-workflows 仓库是 public，或者在同一个 organization
2. 确认 workflow 文件路径正确：`<orgname>/cicd-workflows/.github/workflows/build.yml@main`
3. 确认 reusable workflow 有 `workflow_call` 触发器
4. 确认已将 `<orgname>` 替换为实际的用户名或组织名

### 问题 2: Tag 创建后 workflow 没有触发

**检查步骤**:
1. 确认 caller workflow 的 `on.push.tags` 配置正确
2. 确认 tag 名称匹配模式（如 `test-*`）
3. 查看 Actions 页面是否有排队中的 workflow

### 问题 3: Tag 没有创建

**检查步骤**:
1. 查看 build.yml/test.yml 的执行日志
2. 确认 `PAT_TOKEN` secret 配置正确
3. 确认 PAT 有 `repo` 权限

### 问题 4: 权限错误

**检查步骤**:
1. 确认 `PAT_TOKEN` 有 `repo` 和 `workflow` 权限
2. 如果是 organization 仓库，确认 workflow 权限设置允许调用外部 reusable workflow

---

## 📊 触发规则总结

| 触发条件 | Caller Workflow | Reusable Workflow |
|---------|----------------|-------------------|
| Push to main/master | demo-app/build.yml | cicd-workflows/build.yml |
| test-* tag | demo-app/test.yml | cicd-workflows/test.yml |
| deploy-* tag | demo-app/deploy.yml | cicd-workflows/deploy.yml |

---

## 🧹 清理资源

```bash
# 删除 GitHub 仓库（可选）
gh repo delete <orgname>/cicd-workflows --yes
gh repo delete <orgname>/demo-app --yes

# 删除 PAT（可选）
# GitHub Settings → Developer settings → Personal access tokens → 删除对应 token
```

