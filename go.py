"""
一键启动：FastAPI + ngrok。ngrok公网URL会写入 ngrok_url.txt
"""
import time
import threading
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(__file__))

# ---- 1. 启动 FastAPI 在新线程 ----
import uvicorn
from main import app

def run_fastapi():
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")

t = threading.Thread(target=run_fastapi, daemon=True)
t.start()
time.sleep(2)  # 等FastAPI就绪

# ---- 2. 启动 ngrok ----
from dotenv import load_dotenv
load_dotenv()

token = os.getenv("NGROK_AUTH_TOKEN", "")
print(f"[ngrok] auth_token present: {bool(token)}")

from pyngrok import ngrok, conf
conf.get_default().auth_token = token
conf.get_default().monitor_thread = False

try:
    tunnel = ngrok.connect(8000, "http")
    public_url = tunnel.public_url
    webhook_url = f"{public_url}/webhook"
    
    msg = f"ngrok_url={public_url}\nwebhook={webhook_url}\n"
    print(msg)
    
    with open("ngrok_url.txt", "w", encoding="utf-8") as f:
        f.write(msg)
    
    print("[OK] ngrok URL已写入 ngrok_url.txt")
    print("[OK] 现在可以拨打 +13414418216 测试")
    print("[OK] 按 Ctrl+C 停止")
    
    # 保持运行
    while True:
        time.sleep(1)
except Exception as e:
    print(f"[ERROR] ngrok启动失败: {e}")
    print("[INFO] FastAPI仍在运行: http://localhost:8000/health")
    while True:
        time.sleep(1)