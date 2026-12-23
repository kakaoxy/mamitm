#!/usr/bin/env python3
"""线索批量导入脚本.

从 Excel 读取线索数据，通过后端 API 批量创建线索。
用法:
  # 试运行（不实际写入，仅打印映射结果）
  python import_leads.py --dry-run

  # 实际导入
  python import_leads.py --username admin --password 'Fdd123..'

  # 指定 Excel 路径
  python import_leads.py --excel ./leads.xlsx --username admin --password 'Fdd123..'

  # 修复已导入线索的 created_at（按导入顺序匹配 Excel 行）
  python import_leads.py --excel ./leads.xlsx --fix-existing --username admin --password 'Fdd123..'

环境变量:
  IMPORT_USERNAME  登录用户名 (默认 admin)
  IMPORT_PASSWORD  登录密码
  API_BASE         API 地址 (默认 https://fangmengchina.com/api/v1)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

# ─── Windows 控制台 UTF-8 修复 ──────────────────────────
# Windows PowerShell 默认编码非 UTF-8，输出中文会触发 UnicodeEncodeError 静默崩溃
# 必须在所有 print 之前强制重配置 stdout/stderr
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        # reconfigure 不可用时回退到替换 stream
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ─── 依赖检查 ───────────────────────────────────────────
try:
    from openpyxl import load_workbook
except ImportError:
    print("[ERROR] 缺少 openpyxl 依赖，请先安装:")
    print("  pip install openpyxl")
    sys.exit(1)

# ─── 配置 ───────────────────────────────────────────────
DEFAULT_API_BASE = "https://fangmengchina.com/api/v1"
DEFAULT_EXCEL = "leads.xlsx"
SHEET_NAME = "线索表"
REQUEST_DELAY = 0.3  # 请求间隔(秒)，避免触发速率限制
MAX_RETRIES = 3

# 结论 -> LeadStatus 映射
STATUS_MAP = {
    "待看": "pending_visit",
    "待谈": "pending_visit",
    "放弃": "rejected",
}


# ─── HTTP 工具 ──────────────────────────────────────────
def api_request(
    method: str,
    path: str,
    api_base: str,
    token: str | None = None,
    body: dict | None = None,
) -> dict:
    """发送 API 请求，返回响应 JSON."""
    url = f"{api_base}{path}"
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {err_body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"URL Error: {e.reason}") from e


def login(api_base: str, username: str, password: str) -> str:
    """登录后台，返回 access_token."""
    resp = api_request("POST", "/auth/login", api_base, body={
        "username": username,
        "password": password,
    })
    token = resp.get("access_token")
    if not token:
        raise RuntimeError(f"login failed, response: {resp}")
    return token


# ─── 数据转换 ───────────────────────────────────────────
def to_float(val) -> float | None:
    """安全转换为 float，失败返回 None."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().replace(" ", "").replace("-", "")
    if not s:
        return None
    try:
        return float(Decimal(s))
    except (InvalidOperation, ValueError):
        return None


# 匹配 "2026年7月13日" / "2026年07月05日" 等中文日期
_CN_DATE_RE = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日")


def parse_lead_date(val) -> str | None:
    """将中文日期字符串 'YYYY年M月D日' 解析为 ISO 8601 datetime（UTC）.

    解析失败返回 None，由调用方/Schema 默认值兜底。
    返回 ISO 字符串而非 datetime 对象，因为 JSON 序列化需要字符串。
    """
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.astimezone(timezone.utc).isoformat()
    s = str(val).strip()
    if not s:
        return None
    m = _CN_DATE_RE.search(s)
    if not m:
        return None
    try:
        dt = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=timezone.utc)
        return dt.isoformat()
    except ValueError:
        return None


def convert_layout(val) -> str | None:
    """户型转换: '2房1厅1卫' -> '2室1厅1卫'."""
    if not val:
        return None
    return str(val).strip().replace("房", "室")


def build_remarks(row_vals: dict) -> str | None:
    """将额外信息拼接为备注."""
    parts = []
    recommender = row_vals.get("推荐人")
    if recommender:
        parts.append(f"推荐人: {recommender}")

    buy_price = to_float(row_vals.get("买入价"))
    if buy_price and buy_price > 0:
        parts.append(f"买入价: {buy_price}万")

    target_unit = row_vals.get("目标单价")
    if target_unit and str(target_unit).strip() not in ("0", "0.0"):
        parts.append(f"目标单价: {target_unit}")

    note = row_vals.get("备注")
    if note and str(note).strip():
        parts.append(f"备注: {note}")

    viewing_date = row_vals.get("看房日期")
    if viewing_date and str(viewing_date).strip():
        parts.append(f"看房日期: {viewing_date}")

    return " | ".join(parts) if parts else None


def map_row(row: tuple, headers: list[str]) -> dict:
    """将 Excel 行映射为 LeadCreate payload."""
    row_dict = {headers[i]: row[i] for i in range(min(len(headers), len(row)))}

    community_name = row_dict.get("小区")
    if not community_name or not str(community_name).strip():
        return {}

    conclusion = str(row_dict.get("结论") or "").strip()
    status = STATUS_MAP.get(conclusion, "pending_assessment")

    payload = {
        "community_name": str(community_name).strip(),
        "layout": convert_layout(row_dict.get("户型（户型图）")),
        "orientation": str(row_dict.get("朝向") or "").strip() or None,
        "floor_info": str(row_dict.get("楼层") or "").strip() or None,
        "area": to_float(row_dict.get("面积")),
        "total_price": to_float(row_dict.get("总价")),
        "unit_price": to_float(row_dict.get("单价")),
        "eval_price": to_float(row_dict.get("目标价")),
        "district": str(row_dict.get("区域") or "").strip() or None,
        "business_area": str(row_dict.get("商圈") or "").strip() or None,
        "remarks": build_remarks(row_dict),
        "status": status,
        "is_hot": 0,
        "images": [],
        "created_at": parse_lead_date(row_dict.get("线索日期")),
    }
    return {k: v for k, v in payload.items() if v is not None}


# ─── 主流程 ─────────────────────────────────────────────
def list_all_leads(api_base: str, token: str, delay: float) -> list[dict]:
    """分页拉取全部线索，返回列表（按 created_at DESC，与服务端排序一致）."""
    all_leads: list[dict] = []
    page = 1
    page_size = 200
    while True:
        resp = api_request("GET", f"/leads?page={page}&page_size={page_size}", api_base, token=token)
        items = resp.get("items", [])
        all_leads.extend(items)
        total = resp.get("total", 0)
        if len(all_leads) >= total or not items:
            break
        page += 1
        time.sleep(delay)
    return all_leads


def fix_existing(args, leads: list[tuple[int, dict]]) -> None:
    """修复已导入线索的 created_at.

    策略：列出最近 --since-hours 小时内创建的线索，按 created_at ASC 排序
    （即导入顺序，因为导入是顺序执行的），与 Excel 行一一匹配后通过 PUT 更新。
    """
    print(f"\n[STEP3] logging in: {args.api_base} (user: {args.username})", flush=True)
    token = login(args.api_base, args.username, args.password)
    print("[STEP3] login OK", flush=True)

    print(f"[STEP4] fetching all leads from API...", flush=True)
    all_leads = list_all_leads(args.api_base, token, args.delay)
    print(f"  total leads in DB: {len(all_leads)}", flush=True)

    # 按时间窗口过滤：只保留最近 since_hours 内创建的（即本次导入的批次）
    now_utc = datetime.now(timezone.utc)
    cutoff = now_utc - timedelta(hours=args.since_hours)

    def _parse_created_at(lead: dict) -> datetime | None:
        raw = lead.get("created_at")
        if not raw:
            return None
        try:
            # 处理带 Z 后缀和不带的 ISO 格式
            return datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            return None

    recent = []
    for lead in all_leads:
        ca = _parse_created_at(lead)
        if ca and ca >= cutoff:
            recent.append(lead)

    # 按 created_at ASC 排序 → 还原导入顺序（先导入的 created_at 更早）
    recent.sort(key=lambda l: l.get("created_at") or "")
    print(f"  leads in last {args.since_hours}h: {len(recent)}", flush=True)

    if len(recent) != len(leads):
        print(
            f"[WARNING] DB leads count ({len(recent)}) != Excel rows ({len(leads)}). "
            f"Will match min({len(recent)}, {len(leads)}) pairs.",
            flush=True,
        )

    # 取较小值，避免越界
    match_count = min(len(recent), len(leads))
    if match_count == 0:
        print("[ERROR] no leads to fix. Try increasing --since-hours.", flush=True)
        sys.exit(1)

    print(f"\n[STEP5] fixing created_at for {match_count} leads...", flush=True)
    success = 0
    failed = 0
    errors = []

    for i in range(match_count):
        lead = recent[i]
        excel_idx, payload = leads[i]
        target_created_at = payload.get("created_at")

        if not target_created_at:
            print(f"[{i+1}/{match_count}] row{excel_idx} {lead.get('community_name', '?')} -> SKIP (no date in Excel)", flush=True)
            continue

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                api_request(
                    "PUT",
                    f"/leads/{lead['id']}",
                    args.api_base,
                    token=token,
                    body={"created_at": target_created_at},
                )
                print(
                    f"[{i+1}/{match_count}] row{excel_idx} {lead.get('community_name', '?')} "
                    f"-> {target_created_at[:10]} OK",
                    flush=True,
                )
                success += 1
                break
            except Exception as e:
                if attempt < MAX_RETRIES:
                    print(f"  retry {attempt}/{MAX_RETRIES}...", flush=True)
                    time.sleep(1)
                else:
                    print(f"[{i+1}/{match_count}] row{excel_idx} {lead.get('community_name', '?')} -> FAIL: {e}", flush=True)
                    failed += 1
                    errors.append({"row": excel_idx, "lead_id": lead.get("id"), "error": str(e)})

        time.sleep(args.delay)

    # 汇总
    print(f"\n{'='*50}", flush=True)
    print(f"[DONE] fix_existing: success={success}, failed={failed}", flush=True)
    if errors:
        print("\nfailed details:", flush=True)
        for err in errors:
            print(f"  row{err['row']} lead={err['lead_id']}: {err['error']}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="batch import leads to fangmengchina.com")
    parser.add_argument("--excel", default=DEFAULT_EXCEL, help="Excel file path (default: leads.xlsx)")
    parser.add_argument("--api-base", default=os.environ.get("API_BASE", DEFAULT_API_BASE), help="API base URL")
    parser.add_argument("--username", default=os.environ.get("IMPORT_USERNAME", "admin"), help="login username")
    parser.add_argument("--password", default=os.environ.get("IMPORT_PASSWORD", ""), help="login password")
    parser.add_argument("--dry-run", action="store_true", help="dry run (no actual write)")
    parser.add_argument("--delay", type=float, default=REQUEST_DELAY, help="request delay in seconds")
    parser.add_argument(
        "--fix-existing",
        action="store_true",
        help="fix created_at for already-imported leads (PUT update, no new records created)",
    )
    parser.add_argument(
        "--since-hours",
        type=float,
        default=2.0,
        help="only fix leads created within last N hours (default: 2.0, used with --fix-existing)",
    )
    args = parser.parse_args()

    # 立即打印确认脚本在运行
    print(f"[START] script started, dry_run={args.dry_run}, fix_existing={args.fix_existing}", flush=True)
    print(f"[CONFIG] excel={args.excel}", flush=True)
    print(f"[CONFIG] api_base={args.api_base}", flush=True)
    print(f"[CONFIG] username={args.username}", flush=True)

    if not args.dry_run and not args.password:
        print("[ERROR] password required (use --password or IMPORT_PASSWORD env)", flush=True)
        sys.exit(1)

    # 检查文件是否存在
    if not os.path.exists(args.excel):
        print(f"[ERROR] file not found: {args.excel}", flush=True)
        print(f"  current dir: {os.getcwd()}", flush=True)
        print(f"  files in dir: {os.listdir('.')}", flush=True)
        sys.exit(1)

    # 读取 Excel
    print(f"[STEP1] reading Excel: {args.excel}", flush=True)
    wb = load_workbook(args.excel, data_only=True)
    print(f"  sheets: {wb.sheetnames}", flush=True)

    if SHEET_NAME not in wb.sheetnames:
        print(f"[ERROR] sheet '{SHEET_NAME}' not found, available: {wb.sheetnames}", flush=True)
        sys.exit(1)

    ws = wb[SHEET_NAME]
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 2:
        print(f"[ERROR] no data rows (only {len(rows)} rows total)", flush=True)
        sys.exit(1)

    headers = [str(h).strip() if h else "" for h in rows[0]]
    data_rows = rows[1:]
    print(f"  total rows: {len(data_rows)}, headers: {headers}", flush=True)

    # 映射数据
    leads = []
    skip_count = 0
    for idx, row in enumerate(data_rows, 1):
        payload = map_row(row, headers)
        if not payload:
            skip_count += 1
            continue
        leads.append((idx, payload))

    print(f"[STEP2] valid leads: {len(leads)}, skipped: {skip_count}", flush=True)

    if args.dry_run:
        print("\n=== DRY RUN: first 5 mapped leads ===", flush=True)
        for idx, payload in leads[:5]:
            print(f"\n[row {idx}] {payload['community_name']}", flush=True)
            print(json.dumps(payload, ensure_ascii=False, indent=2), flush=True)
        # 统计有/无 created_at 的行数
        with_date = sum(1 for _, p in leads if p.get("created_at"))
        print(f"\n[DRY RUN] {len(leads)} leads ready, {with_date} with created_at.", flush=True)
        print("Remove --dry-run to import.", flush=True)
        return

    # 修复模式：不创建新线索，仅更新已导入线索的 created_at
    if args.fix_existing:
        fix_existing(args, leads)
        return

    # 实际导入
    print(f"\n[STEP3] logging in: {args.api_base} (user: {args.username})", flush=True)
    token = login(args.api_base, args.username, args.password)
    print("[STEP3] login OK", flush=True)

    success = 0
    failed = 0
    errors = []

    for i, (idx, payload) in enumerate(leads, 1):
        community = payload["community_name"]
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = api_request("POST", "/leads", args.api_base, token=token, body=payload)
                lead_id = resp.get("id", "?")
                print(f"[{i}/{len(leads)}] row{idx} {community} -> OK (id={lead_id})", flush=True)
                success += 1
                break
            except Exception as e:
                if attempt < MAX_RETRIES:
                    print(f"  retry {attempt}/{MAX_RETRIES}...", flush=True)
                    time.sleep(1)
                else:
                    print(f"[{i}/{len(leads)}] row{idx} {community} -> FAIL: {e}", flush=True)
                    failed += 1
                    errors.append({"row": idx, "community": community, "error": str(e)})

        time.sleep(args.delay)

    # 汇总
    print(f"\n{'='*50}", flush=True)
    print(f"[DONE] success={success}, failed={failed}", flush=True)
    if errors:
        print("\nfailed details:", flush=True)
        for err in errors:
            print(f"  row{err['row']} {err['community']}: {err['error']}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        print("[FATAL] unhandled exception:", flush=True)
        traceback.print_exc()
        sys.exit(1)
