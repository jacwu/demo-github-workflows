# Local Python Webhook Server - GitHub Webhook Relay
#
# 接收 GitHub Organization Webhook，转发到 webhook-relay 仓库的 relay.yml
# 
# 链式触发流程：
#   Push to main → Build → Test → Deploy
#                    ↓        ↓
#              test-* tag  deploy-* tag

from flask import Flask, request, jsonify
import logging
import json
import hmac
import hashlib
import os
import requests
from dotenv import load_dotenv

# 加载 .env 文件
load_dotenv()

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)


@app.route("/api/github-webhook", methods=["POST"])
def github_webhook():
    """
    处理 GitHub Webhook 请求，转发到 relay.yml
    """
    logger.info("📬 Received GitHub webhook request")
    
    # ========================================
    # 1. 验证 Webhook Secret（可选但推荐）
    # ========================================
    webhook_secret = os.environ.get("WEBHOOK_SECRET")
    if webhook_secret:
        signature = request.headers.get("X-Hub-Signature-256", "")
        if not verify_signature(request.data, webhook_secret, signature):
            logger.warning("❌ Invalid webhook signature")
            return jsonify({"error": "Invalid signature"}), 401
    
    # ========================================
    # 2. 解析事件
    # ========================================
    event_type = request.headers.get("X-GitHub-Event", "")
    
    try:
        payload = request.get_json()
    except Exception:
        logger.error("❌ Invalid JSON payload")
        return jsonify({"error": "Invalid JSON"}), 400
    
    logger.info(f"📋 Event type: {event_type}")
    
    # ========================================
    # 3. 根据事件类型处理
    # ========================================
    relay_payload = None
    
    # ----------------------------------------
    # PUSH 事件
    # ----------------------------------------
    if event_type == "push":
        ref = payload.get("ref", "")
        
        # 忽略 tag push（由 create 事件处理）
        if ref.startswith("refs/tags/"):
            logger.info("⏭️ Tag push ignored (handled by create event)")
            return jsonify({"skipped": True, "reason": "Tag push"})
        
        branch = ref.replace("refs/heads/", "")
        repository = payload["repository"]["full_name"]
        sha = payload.get("after", "")
        sender = payload.get("sender", {}).get("login", "")
        
        logger.info(f"📤 Push to {branch} ({sha[:7]})")
        
        # 只处理 main/master 分支
        if branch in ["main", "master"]:
            relay_payload = {
                "event_type": "push",
                "repository": repository,
                "ref": branch,
                "sha": sha,
                "sender": sender
            }
        else:
            logger.info(f"⏭️ Branch {branch} not watched")
            return jsonify({"skipped": True, "reason": f"Branch {branch} not watched"})
    
    # ----------------------------------------
    # CREATE 事件（Tag 创建）
    # ----------------------------------------
    elif event_type == "create":
        ref_type = payload.get("ref_type", "")
        
        # 只处理 tag
        if ref_type != "tag":
            logger.info(f"⏭️ Create {ref_type} ignored")
            return jsonify({"skipped": True, "reason": f"Create {ref_type}"})
        
        tag = payload.get("ref", "")
        repository = payload["repository"]["full_name"]
        sender = payload.get("sender", {}).get("login", "")
        
        logger.info(f"🏷️ Tag created: {tag}")
        
        # 只处理 test-* 和 deploy-* tag（链式触发）
        if tag.startswith("test-") or tag.startswith("deploy-"):
            # 获取 tag 对应的 commit SHA
            tag_sha = get_tag_sha(repository, tag)
            
            relay_payload = {
                "event_type": "tag-created",
                "repository": repository,
                "ref": tag,
                "sha": tag_sha,
                "sender": sender
            }
        else:
            logger.info(f"⏭️ Tag {tag} not in chain (test-*, deploy-*)")
            return jsonify({"skipped": True, "reason": f"Tag {tag} not in pipeline chain"})
    
    # ----------------------------------------
    # PING 事件（Webhook 测试）
    # ----------------------------------------
    elif event_type == "ping":
        logger.info("🏓 Ping received!")
        return jsonify({"success": True, "message": "Pong!"})
    
    # ----------------------------------------
    # 其他事件
    # ----------------------------------------
    else:
        logger.info(f"⏭️ Event {event_type} not handled")
        return jsonify({"skipped": True, "reason": f"Event {event_type} not handled"})
    
    # ========================================
    # 4. 触发 relay.yml
    # ========================================
    if not relay_payload:
        return jsonify({"skipped": True, "reason": "No payload"})
    
    success = trigger_relay_workflow(relay_payload)
    
    if success:
        logger.info("✅ Relay triggered successfully!")
        return jsonify({"success": True, **relay_payload})
    else:
        logger.error("❌ Failed to trigger relay")
        return jsonify({"success": False, "error": "Failed to trigger relay"}), 500


@app.route("/health", methods=["GET"])
def health_check():
    """健康检查端点"""
    return jsonify({"status": "healthy", "service": "github-webhook-relay"})


def verify_signature(payload_body: bytes, secret: str, signature: str) -> bool:
    """验证 GitHub Webhook 签名"""
    if not signature:
        return False
    
    expected = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        payload_body,
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(expected, signature)


def get_tag_sha(repo: str, tag: str) -> str:
    """获取 tag 对应的 commit SHA"""
    pat_token = os.environ.get("PAT_TOKEN", "")
    
    try:
        response = requests.get(
            f"https://api.github.com/repos/{repo}/git/refs/tags/{tag}",
            headers={
                "Authorization": f"Bearer {pat_token}",
                "Accept": "application/vnd.github+json"
            }
        )
        if response.ok:
            data = response.json()
            return data.get("object", {}).get("sha", "")
    except Exception as e:
        logger.error(f"Failed to get tag SHA: {e}")
    
    return ""


def trigger_relay_workflow(payload: dict) -> bool:
    """触发 webhook-relay 仓库的 relay.yml"""
    pat_token = os.environ.get("PAT_TOKEN", "")
    org = os.environ.get("GITHUB_ORG", "")  # 你的 GitHub 用户名或组织名
    
    if not pat_token or not org:
        logger.error("Missing PAT_TOKEN or GITHUB_ORG environment variable")
        return False
    
    api_url = f"https://api.github.com/repos/{org}/webhook-relay/actions/workflows/relay.yml/dispatches"
    
    logger.info(f"🎯 Triggering relay: {payload['event_type']} → {payload['ref']}")
    
    try:
        response = requests.post(
            api_url,
            headers={
                "Authorization": f"Bearer {pat_token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "Local-Python-Webhook"
            },
            json={
                "ref": "main",
                "inputs": {
                    "event_type": payload["event_type"],
                    "repository": payload["repository"],
                    "ref": payload["ref"],
                    "sha": payload["sha"],
                    "sender": payload.get("sender", "")
                }
            }
        )
        
        # GitHub API 返回 204 表示成功
        return response.status_code == 204
        
    except Exception as e:
        logger.error(f"Failed to trigger relay: {e}")
        return False


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("DEBUG", "false").lower() == "true"
    
    logger.info(f"🚀 Starting webhook server on port {port}")
    logger.info(f"📍 Webhook URL: http://localhost:{port}/api/github-webhook")
    
    app.run(host="0.0.0.0", port=port, debug=debug)
