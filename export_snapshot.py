#!/usr/bin/env python3
"""从 Neon 只读导出 app 快照 snapshot.json。

用法：
    export NEON_DATABASE_URL="postgresql://user:pass@host/neondb?sslmode=require"
    python3 export_snapshot.py

依赖：pip3 install "psycopg[binary]>=3.1"
输出：当前目录下的 snapshot.json.gz（gzip 压缩，默认 compresslevel=9）

只读：脚本里只有 SELECT，不执行任何 INSERT/UPDATE/DELETE/DDL。
"""
import gzip
import json
import os
import sys
from datetime import datetime, timezone, timedelta

try:
    import psycopg
except ImportError:
    sys.exit("缺少 psycopg，请先执行：pip3 install \"psycopg[binary]>=3.1\"")

DSN = os.environ.get("NEON_DATABASE_URL")
if not DSN:
    sys.exit("请设置环境变量 NEON_DATABASE_URL")

QUERIES = {
    "pictures": """
        SELECT id, url, color_id AS "colorId", scale, date::text AS "date",
               journey_id AS "journeyId", mid, has_person AS "hasPerson",
               outfit_journey_id AS "outfitJourneyId"
        FROM picture
        ORDER BY date DESC NULLS LAST, id DESC
    """,
    "videos": """
        SELECT id, url, cover, scale, classification, date::text AS "date",
               journey_id AS "journeyId", mid, bvid, has_person AS "hasPerson",
               outfit_journey_id AS "outfitJourneyId"
        FROM video
        ORDER BY date DESC NULLS LAST, id DESC
    """,
    "journeys": """
        SELECT id, name, description, cover, classification,
               recording_date::text AS "recordingDate",
               broadcast_date::text AS "broadcastDate",
               parent_id AS "parentId", level, city_id AS "cityId",
               has_pic AS "hasPic", has_video AS "hasVideo", sort,
               min_date::text AS "minDate", max_date::text AS "maxDate"
        FROM journey
        WHERE is_del = false
        ORDER BY id DESC
    """,
    "cities": """
        SELECT id, name FROM city ORDER BY id
    """,
    "outfits": """
        SELECT o.id, o.name, o.description, o.outfit_cover AS "outfitCover",
               o.classification, o.has_pic AS "hasPic", o.has_video AS "hasVideo",
               o.include_shared_media AS "includeSharedMedia",
               o.part_detail AS "partDetail",
               COALESCE(
                   (SELECT json_agg(r.journey_id ORDER BY r.journey_id)
                    FROM journey_outfit_relation r
                    WHERE r.outfit_journey_id = o.id),
                   '[]'::json
               ) AS "relatedJourneyIds"
        FROM outfit o
        WHERE o.is_del = false
        ORDER BY o.id DESC
    """,
}

def normalize(value):
    if hasattr(value, "isoformat"):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    return value

def main():
    result = {}
    with psycopg.connect(DSN, autocommit=True) as conn:
        with conn.cursor() as cur:
            for key, sql in QUERIES.items():
                cur.execute(sql)
                cols = [d.name for d in cur.description]
                rows = []
                for row in cur.fetchall():
                    item = {}
                    for col, val in zip(cols, row):
                        if col == "partDetail":
                            item[col] = val if isinstance(val, dict) else None
                        else:
                            item[col] = normalize(val)
                    rows.append(item)
                result[key] = rows
                print(f"{key}: {len(rows)} 条", file=sys.stderr)

    result["generatedAt"] = datetime.now(timezone(timedelta(hours=8))).isoformat()
    # 输出 gzip 压缩文件：Gitee raw 对 >10MB 的公开文件要求登录，
    # 41MB 的 JSON 压缩后约 4MB，可免登录直链访问。
    out = os.environ.get("SNAPSHOT_OUT", "snapshot.json.gz")
    raw = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    with gzip.open(out, "wb", compresslevel=9) as f:
        f.write(raw)
    size = os.path.getsize(out)
    print(f"已写出 {out} ({size/1024:.1f} KB，原始 {len(raw)/1024:.1f} KB)", file=sys.stderr)

if __name__ == "__main__":
    main()
