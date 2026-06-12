# 园区语音AI访客登记系统

端到端 Voice Agent —— 访客拨打电话，AI自动接听并采集信息，微信实时推送。

---

## 🎬 演示

- 📹 [演示视频](demo/telephone.mp4) — 拨打电话到微信推送全流程
- 🎵 [通话录音](demo/telephone.wav) — VAPI通话音频

---

## 架构

```
访客手机 ──PSTN──▶ VAPI.ai ──Webhook──▶ Python FastAPI ──▶ 微信(Server酱)
                      │                      │
                  OpenAI STT              SQLite
                  OpenAI LLM
                  Vapi TTS
```

| 层 | 选型 | 说明 |
|---|------|------|
| 语音网关 | VAPI.ai | 托管号码 + STT/TTS/LLM编排，$10试用金覆盖Demo |
| 语音识别 | OpenAI GPT-4o Transcribe (zh) | 中文识别率最高 |
| 对话模型 | OpenAI GPT 5.4 | 自然对话聚合采 |
| 语音合成 | Vapi Elliot | 内置免费TTS（ElevenLabs可作为升级项） |
| 后端 | Python FastAPI | 单文件，接收回调 → 存SQLite → 推送微信 |
| 内网穿透 | ngrok (pyngrok) | 免费隧道，VAPI可回调本地服务 |
| 微信推送 | Server酱 | 扫码即用，无需企业认证 |

---

## 部署步骤

### 1. 环境

```bash
pip install -r requirements.txt
```

### 2. 配置 `.env`

```env
SENDKEY=SCTxxxxxxxx        # Server酱 SendKey (sct.ftqq.com 微信扫码)
NGROK_AUTH_TOKEN=xxxxxxxx  # ngrok Authtoken (dashboard.ngrok.com 免费注册)
```

### 3. 启动

```bash
python go.py
```

自动打开ngrok隧道，VAPI回调地址写入 `ngrok_url.txt`。

### 4. VAPI配置

| 设置 | 值 |
|------|-----|
| Transcriber | OpenAI / Chinese / GPT-4o Transcribe |
| Model | OpenAI / GPT 5.4 |
| Voice | Vapi / Elliot |
| Tool → submit_visitor | POST `{ngrok_url}/webhook` |

Tool参数: `plate`, `company`, `purpose`, `phone` (均为string/required)

### 5. 测试

拨打VAPI号码 → 自然对话 → 数秒后微信收到访客通知。

---

## 文件结构

```
voice-agent/
├── main.py          # FastAPI后端 (webhook + SQLite + Server酱)
├── go.py            # 一键启动 (FastAPI + ngrok)
├── requirements.txt
├── .env.example
├── .gitignore
├── demo/
│   ├── telephone.mp4
│   └── telephone.wav
└── README.md
```

---

## 耗时

从接通到微信消息发出 < 25秒（3轮对话）。