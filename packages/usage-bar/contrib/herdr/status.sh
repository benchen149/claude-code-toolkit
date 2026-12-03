#!/bin/sh
# 給 herdr 的 tab_bar_right command 項目用：輸出一行 Claude Code /usage 摘要（百分比 + 重置倒數與日期）。
# 用量 >= 80% 在該段前面加 "!"。取不到資料時不輸出，herdr 會自動清空該項目。
# 需先用 pipx 安裝 claude-usage-bar：這裡直接借用它的 python 環境與 fetch_usage()。
BIN=$(command -v claude-usage-bar) || exit 1
PY=$(head -1 "$BIN" | sed 's/^#!//')
exec "$PY" - <<'PY'
import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from claude_usage_bar.usage_fetcher import fetch_usage

WARN = 80


def countdown(reset, with_time):
    """"Dec 3, 12:59am (Asia/Taipei)" -> "2h31m (12/3 00:59)"；解析失敗回傳 None。"""
    m = re.match(r"(\w+ \d+),\s*(\d+)(?::(\d+))?\s*([ap]m)(?:\s*\((.+?)\))?", reset or "", re.I)
    if not m:
        return None
    day, hour, minute, ampm, tzname = m.groups()
    try:
        tz = ZoneInfo(tzname) if tzname else None
        now = datetime.now(tz)
        t = datetime.strptime(f"{now.year} {day} {hour}:{minute or '00'} {ampm.upper()}", "%Y %b %d %I:%M %p")
        t = t.replace(tzinfo=tz) if tz else t.astimezone()
        if t < now - timedelta(days=1):  # 跨年
            t = t.replace(year=t.year + 1)
    except (ValueError, KeyError):
        return None
    mins = max(0, int((t - now).total_seconds() // 60))
    d, h, mi = mins // 1440, mins // 60 % 24, mins % 60
    left = f"{d}d{h}h" if d else f"{h}h{mi:02d}m" if h else f"{mi}m"
    when = f"{t.month}/{t.day}" + (f" {t:%H:%M}" if with_time else "")
    return f"{left} ({when})"


def seg(label, pct, reset, with_time):
    text = f"{'!' if pct >= WARN else ''}{label} {pct}%"
    left = countdown(reset, with_time)
    return f"{text} {left}" if left else text


s = fetch_usage(timeout=15)
if s.error or s.session_percent is None or s.week_percent is None:
    raise SystemExit(1)
print(seg("Session", s.session_percent, s.session_reset, True) + " | " + seg("Week", s.week_percent, s.week_reset, False))
PY
