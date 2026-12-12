from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field

import asyncio
import logging
import sys
import uuid
from contextlib import asynccontextmanager

import db
from bmi import BMI

# ---------- 日志：写到 stdout，带时间/级别/请求编号 ----------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
    stream=sys.stdout,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """服务启动时建表，关闭时打印一行"""
    db.init_db()
    logger.info("数据库就绪：%s", db.DB_PATH)
    yield
    logger.info("服务关闭")


app = FastAPI(title="Agent 方向 · 任务二", version="0.5.0", lifespan=lifespan)


@app.middleware("http")
async def add_request_id(request, call_next):
    """给每个请求一个编号，前后日志用同一个编号串起来"""
    rid = uuid.uuid4().hex[:8]
    logger.info("[%s] → %s %s", rid, request.method, request.url.path)
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    logger.info("[%s] ← %s", rid, response.status_code)
    return response



# ---------- ① 无参数 ----------
@app.get("/hello")
async def hello() -> dict[str, str]:
    return {"message": "你好"}


# ---------- ② 路径参数 ----------
@app.get("/greet/{name}")
async def greet(name: str) -> dict[str, str]:
    return {"message": f"你好，{name}！"}


# ---------- ③ 查询参数 ----------
@app.get("/search")
async def search(q: str, limit: int = 5) -> dict[str, object]:
    results = [f"{q}的第{i}条" for i in range(1, limit + 1)]
    return {"query": q, "limit": limit, "results": results}


# ---------- ④ 请求体 + Pydantic 校验 ----------
class BMIRequest(BaseModel):
    height: float = Field(..., gt=0, le=3, description="身高（米）")
    weight: float = Field(..., gt=0, le=500, description="体重（公斤）")


@app.post("/bmi")
async def calc_bmi_api(req: BMIRequest) -> dict[str, object]:
    person = BMI(req.height, req.weight)
    label, tip = person.judge()
    return {"bmi": round(person.value(), 2), "label": label, "tip": tip}


# ---------- ④b 数据库 CRUD（SQLite）----------
class BmiRecord(BaseModel):
    """一条记录的返回形状"""

    id: int
    height: float
    weight: float
    bmi: float
    label: str
    created_at: str


@app.post("/bmi/save", response_model=BmiRecord)
async def save_bmi(req: BMIRequest) -> BmiRecord:
    """算完顺便存进数据库，返回带 id 的完整记录（Create）"""
    person = BMI(req.height, req.weight)
    label, _tip = person.judge()
    value = round(person.value(), 2)
    new_id = db.add_record(req.height, req.weight, value, label)
    record = db.get_record(new_id)
    if record is None:                       # 理论上不会发生
        raise HTTPException(status_code=500, detail="保存后读取失败")
    return BmiRecord(**record)


@app.get("/records")
async def list_records(limit: int = 20) -> dict[str, object]:
    """最近的记录列表（Read）"""
    items = db.list_records(limit)
    return {"count": len(items), "total": db.count_records(), "items": items}


@app.get("/records/{record_id}", response_model=BmiRecord)
async def get_one_record(record_id: int) -> BmiRecord:
    """按 id 取一条（Read）；不存在就 404（统一错误）"""
    record = db.get_record(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"记录 {record_id} 不存在")
    return BmiRecord(**record)


@app.delete("/records/{record_id}")
async def delete_one_record(record_id: int) -> dict[str, object]:
    """按 id 删除（Delete）；没删到就 404"""
    ok = db.delete_record(record_id)
    if not ok:
        raise HTTPException(status_code=404, detail=f"记录 {record_id} 不存在")
    return {"deleted": record_id, "remaining": db.count_records()}


# ---------- ⑤ 健康检查（Docker 用）----------
@app.get("/health")
async def health() -> dict[str, object]:
    return {"status": "ok", "version": app.version, "records": db.count_records()}


# ---------- ⑥ 统一错误响应 ----------
@app.get("/error-demo/{code}")
async def error_demo(code: int) -> dict[str, str]:
    if code == 404:
        raise HTTPException(status_code=404, detail="你要找的东西不存在")
    if code == 500:
        raise HTTPException(status_code=500, detail="服务器内部错误（演示）")
    return {"message": "没有触发错误"}


# ---------- ⑦ SSE 流式输出（任务二核心验收项）----------
@app.get("/stream")
async def stream() -> StreamingResponse:
    """逐字推送：浏览器里能看到文字一个个蹦出来"""

    async def event_gen():
        words = ["你好", "，", "这是", "一次", "流式", "输", "出", "。"]
        for w in words:
            yield f"data: {w}\n\n"       # 两个换行 = 一条消息的结束
            await asyncio.sleep(0.4)      # 模拟大模型逐字生成
        yield "data: [DONE]\n\n"          # 自定义结束标记

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/stream-page", response_class=HTMLResponse)
async def stream_page() -> str:
    """最小网页：用 EventSource 接收 SSE 并实时显示"""
    return """<!doctype html>
<meta charset="utf-8">
<title>SSE 流式测试</title>
<style>body{font-family:system-ui;margin:40px} #out{font-size:24px;line-height:1.9}</style>
<h3>SSE 流式输出演示</h3>
<p>本页会自动连接 /stream，文字会一个一个出现。</p>
<div id="out"></div>
<script>
const es = new EventSource("/stream");
es.onmessage = (e) => {
  if (e.data === "[DONE]") {
    es.close();
    document.getElementById("out").innerHTML +=
      "<br><b style='color:#2e7d32'>&#10003; 流结束</b>";
    return;
  }
  document.getElementById("out").innerHTML += e.data;
};
</script>"""
