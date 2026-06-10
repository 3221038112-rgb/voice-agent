"""
园区语音AI访客登记系统 —— Python后端
接收VAPI回调 -> 存SQLite -> 推微信(Server酱)
"""

import os
import json
import sqlite3
import logging
from datetime import datetime, timezone, timedelta
from contextlib import asynccontextmanager

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

# ---------------------------------------------------------------------------
# 基础配置
# ---------------------------------------------------------------------------
load_dotenv()

SENDKEY = os.getenv("SENDKEY", "")
DB_PATH = os.getenv("DB_PATH", "visitors.db")
TZ = timezone(timedelta(hours=8))  # Asia/Shanghai

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 数据库初始化
# ---------------------------------------------------------------------------
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS visitors (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                plate       TEXT    NOT NULL,
                company     TEXT,
                purpose     TEXT,
                phone       TEXT,
                created_at  TEXT    NOT NULL,
                raw_payload TEXT
            )
        """)
        conn.commit()
    logger.info("Database ready: %s", DB_PATH)


# ---------------------------------------------------------------------------
# FastAPI 生命周期
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="园区门岗VoiceAgent", lifespan=lifespan)


# ---------------------------------------------------------------------------
# 辅助函数：从VAPI回调中提取访客信息
# ---------------------------------------------------------------------------
def extract_visitor(payload: dict) -> dict:
    """从VAPI回调中提取访客信息，兼容多种格式"""

    def try_extract(data):
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except Exception:
                pass
        if not isinstance(data, dict):
            return None
        # 直接就是访客字段
        if data.get("plate"):
            return data
        return None

    # 格式1: toolCalls 数组（OpenAI标准格式）
    for key in ("toolCalls", "tool_calls"):
        tcs = payload.get(key, [])
        for tc in tcs:
            func = tc.get("function") or tc
            if func.get("name") == "submit_visitor":
                args = func.get("arguments", {})
                result = try_extract(args)
                if result:
                    return result

    # 格式2: message.toolCalls（VAPI嵌套格式）
    msg = payload.get("message") or {}
    for key in ("toolCalls", "tool_calls"):
        tcs = msg.get(key, [])
        for tc in tcs:
            func = tc.get("function") or tc
            if func.get("name") == "submit_visitor":
                args = func.get("arguments", {})
                result = try_extract(args)
                if result:
                    return result

    # 格式3: functionCall（旧版OpenAI格式）
    func_call = payload.get("functionCall") or payload.get("function_call") or {}
    if func_call.get("name") == "submit_visitor":
        args = func_call.get("arguments", {})
        result = try_extract(args)
        if result:
            return result

    # 格式4: VAPI end-of-call-report 中的结构化数据
    report = payload.get("endedReason") and payload  # 通话结束报告
    if report:
        for key in ("toolCalls", "tool_calls"):
            tcs = report.get(key, [])
            for tc in tcs:
                func = tc.get("function") or tc
                if func.get("name") == "submit_visitor":
                    args = func.get("arguments", {})
                    result = try_extract(args)
                    if result:
                        return result

    # 格式5: VAPI Tool 直接回调格式 (name + arguments 在顶层)
    if payload.get("name") == "submit_visitor":
        args = payload.get("arguments", {})
        result = try_extract(args)
        if result:
            return result

    # 格式6: toolCall 单对象
    tc = payload.get("toolCall") or payload.get("functionCall") or {}
    if tc.get("name") == "submit_visitor":
        args = tc.get("arguments", {})
        result = try_extract(args)
        if result:
            return result

    # 格式7: 兜底 — transcript中有对话内容
    transcript = payload.get("transcript") or payload.get("artifact", {}).get("transcript", "")
    return {"plate": "", "company": "", "purpose": "", "phone": "", "raw": transcript}


# ---------------------------------------------------------------------------
# 微信推送
# ---------------------------------------------------------------------------
def push_to_wechat(visitor: dict) -> bool:
    """通过Server酱推送访客信息到个人微信"""
    if not SENDKEY:
        logger.warning("SENDKEY not set, skipping push")
        return False

    now_str = datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")
    plate = visitor.get("plate", "未知")
    company = visitor.get("company", "未知")
    purpose = visitor.get("purpose", "未说明")
    phone = visitor.get("phone", "未留")

    title = f"🚗 访客车辆通知 - {plate}"
    content = (
        f"车牌：{plate}\n"
        f"来访单位：{company}\n"
        f"事由：{purpose}\n"
        f"电话：{phone}\n"
        f"入场时间：{now_str}"
    )

    try:
        resp = httpx.post(
            f"https://sctapi.ftqq.com/{SENDKEY}.send",
            json={"title": title, "desp": content},
            timeout=10,
        )
        if resp.status_code == 200:
            logger.info("Server酱 push success for plate=%s", plate)
            return True
        else:
            logger.error("Server酱 push failed: %s", resp.text)
            return False
    except Exception as e:
        logger.error("Server酱 push exception: %s", e)
        return False


# ---------------------------------------------------------------------------
# API 端点
# ---------------------------------------------------------------------------
@app.post("/webhook")
async def webhook(request: Request):
    """VAPI Agent 对话完成后回调该接口"""
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"error": "invalid json"}, status_code=400)

    logger.info("Received VAPI callback: %s", json.dumps(payload, ensure_ascii=False))

    # 提取信息
    visitor = extract_visitor(payload)
    if not visitor:
        return {"ok": True, "note": "no visitor info extracted"}

    now_str = datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S")
    plate = visitor.get("plate", "")
    company = visitor.get("company", "")
    purpose = visitor.get("purpose", "")
    phone = visitor.get("phone", "")

    # 存储
    try:
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "INSERT INTO visitors (plate, company, purpose, phone, created_at, raw_payload) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (plate, company, purpose, phone, now_str, json.dumps(payload, ensure_ascii=False)),
            )
            conn.commit()
        logger.info("Visitor saved: plate=%s company=%s", plate, company)
    except Exception as e:
        logger.error("DB insert error: %s", e)
        return JSONResponse({"error": "db error"}, status_code=500)

    # 推送微信
    push_to_wechat(visitor)

    return {"ok": True, "plate": plate, "time": now_str}


@app.get("/health")
async def health():
    return {"status": "ok", "time": datetime.now(TZ).isoformat()}


@app.get("/visitors")
async def list_visitors(limit: int = 20):
    """查看最近登记的访客（调试用）"""
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, plate, company, purpose, phone, created_at FROM visitors ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# 入口（直接启动用，ngrok需单独开）
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
