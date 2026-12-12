"""数据库层：用标准库 sqlite3 做最简单的增删改查。

设计原则：
1. 只用标准库，不加新依赖（Docker 镜像也小）
2. 连接用完就关（简单可靠，任务量小够用）
3. 返回 dict，方便 FastAPI 直接转 JSON
"""

import sqlite3
from pathlib import Path

# 数据库文件放在项目里的 data/ 目录（Docker 里挂数据卷就挂这个目录）
DB_PATH = Path(__file__).resolve().parent / "data" / "app.db"

CREATE_SQL = """
CREATE TABLE IF NOT EXISTS bmi_records (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    height     REAL    NOT NULL,
    weight     REAL    NOT NULL,
    bmi        REAL    NOT NULL,
    label      TEXT    NOT NULL,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
)
"""


def get_conn() -> sqlite3.Connection:
    """打开一个连接；row_factory 让查询结果能按列名取值"""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """建表（第一次运行时调用；已存在就跳过）"""
    with get_conn() as conn:
        conn.execute(CREATE_SQL)


def add_record(height: float, weight: float, bmi: float, label: str) -> int:
    """插入一条记录，返回自增 id"""
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO bmi_records (height, weight, bmi, label) VALUES (?, ?, ?, ?)",
            (height, weight, bmi, label),
        )
        return int(cur.lastrowid)


def list_records(limit: int = 20) -> list[dict]:
    """按时间倒序取最近的记录"""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, height, weight, bmi, label, created_at "
            "FROM bmi_records ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_record(record_id: int) -> dict | None:
    """按 id 取一条；不存在返回 None"""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, height, weight, bmi, label, created_at "
            "FROM bmi_records WHERE id = ?",
            (record_id,),
        ).fetchone()
        return dict(row) if row else None


def delete_record(record_id: int) -> bool:
    """按 id 删除；删到了返回 True"""
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM bmi_records WHERE id = ?", (record_id,))
        return cur.rowcount > 0


def count_records() -> int:
    """总条数（/health 里用，顺便证明数据库连得上）"""
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM bmi_records").fetchone()
        return int(row["n"])
