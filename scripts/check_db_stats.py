#!/usr/bin/env python3
"""实时数据库状态快照（单一入口）。

历史上有 ``check_db_real.py``（绝对路径指向另一份检出）与 ``check_db_stats.py``
两份重复实现。本脚本是唯一入口：默认使用当前检出下的 ``data/``，可用 ``--db``、
``--data-dir`` 指向隔离数据副本，用 ``--year`` 只看某一年（2025 层级覆盖）。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _score_table(conn: sqlite3.Connection, requested: str) -> str:
    names = [r[0] for r in conn.execute('SELECT name FROM sqlite_master WHERE type="table"')]
    if requested in names:
        return requested
    for name in names:
        if "score" in name.lower() and name != "graduate_score":
            return name
    raise SystemExit("未找到分数表")


def _layer_label(row: tuple[Any, ...], year: int | None) -> str:
    if row[0] == 1:
        label = "L1 双一流"
    elif row[1] == 1:
        label = "L2 省属重点"
    elif row[2] == 1:
        label = "L4 专科"
    else:
        label = "L3 一般本科"
    suffix = f"有{year}数据" if year is not None else "有数据"
    return f"{label}: {row[3]} 校, {row[4]} {suffix} ({row[4] * 100 // row[3]}%)"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default="data/gaokao.db", help="SQLite 数据库路径")
    parser.add_argument("--data-dir", default="data", help="import_checkpoint 所在目录")
    parser.add_argument("--score-table", default="admission_scores", help="分数表名（缺省时自动发现）")
    parser.add_argument("--year", type=int, default=None, help="只看指定年份的层级覆盖")
    args = parser.parse_args()

    conn = sqlite3.connect(args.db, timeout=30)
    try:
        cur = conn.cursor()
        table = _score_table(conn, args.score_table)
        quoted = _quote_ident(table)

        print("=== 当前数据库统计 ===")
        print(f"总分数记录: {cur.execute(f'SELECT COUNT(*) FROM {quoted}').fetchone()[0]} 条")
        for year, count in cur.execute(
            f"SELECT year, COUNT(*) FROM {quoted} GROUP BY year ORDER BY year"
        ):
            print(f"  {year}年: {count} 条")
        has = cur.execute(f"SELECT COUNT(DISTINCT school_id) FROM {quoted}").fetchone()[0]
        total = cur.execute("SELECT COUNT(*) FROM schools").fetchone()[0]
        print(f"有分数院校: {has}/{total} ({has * 100 // total}%)")

        print()
        print("=== Checkpoint状态 ===")
        for name in ("import_checkpoint.json", "import_checkpoint_2025.json"):
            try:
                data = json.loads((Path(args.data_dir) / name).read_text(encoding="utf-8"))
                stats = data.get("stats", {})
                print(
                    f"{name}: {data['school_index']}/{data['total_schools']} - "
                    f"{data.get('current_school', '?')}"
                )
                print(
                    f"  请求: {stats.get('requests', 0)}, 新增: {stats.get('new_scores', 0)}, "
                    f"错误: {stats.get('errors', 0)}"
                )
            except (OSError, ValueError, KeyError) as exc:
                print(f"{name}: {exc}")

        year_clause = ""
        params: tuple[Any, ...] = ()
        if args.year is not None:
            year_clause = "AND a.year = ?"
            params = (args.year,)
        print()
        print(f"=== 层级覆盖情况（{args.year}年） ===" if args.year else "=== 层级覆盖情况 ===")
        rows = cur.execute(
            f"""
            SELECT s.is_double_first_class,
                   CASE WHEN s.ranking IS NOT NULL AND s.ranking <= 300 AND s.is_double_first_class = 0 THEN 1 ELSE 0 END,
                   CASE WHEN s.school_type = '专科' THEN 1 ELSE 0 END,
                   COUNT(DISTINCT s.id) as total,
                   COUNT(DISTINCT CASE WHEN a.id IS NOT NULL {year_clause} THEN s.id END) as has_data
            FROM schools s
            LEFT JOIN {quoted} a ON s.id = a.school_id
            GROUP BY s.is_double_first_class,
                     CASE WHEN s.ranking IS NOT NULL AND s.ranking <= 300 AND s.is_double_first_class = 0 THEN 1 ELSE 0 END,
                     CASE WHEN s.school_type = '专科' THEN 1 ELSE 0 END
            ORDER BY s.is_double_first_class DESC,
                     CASE WHEN s.ranking IS NOT NULL AND s.ranking <= 300 AND s.is_double_first_class = 0 THEN 1 ELSE 0 END DESC
            """,
            params,
        )
        for row in rows:
            print(_layer_label(row, args.year))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
