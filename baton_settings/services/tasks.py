"""Read local task evidence without exposing web credentials or starting assistants."""
from datetime import datetime, timezone
import json
import os
import subprocess as sp

from .. import config
from .runtime import HIDDEN, node


def request(action="list", *args):
    proc = sp.run([node(), "src/tasks.mjs", action, *args], cwd=config.ROOT, capture_output=True,
                  env={**os.environ, "BATON_CONFIG": str(config.CONFIG)}, creationflags=HIDDEN, timeout=14)
    if proc.returncode:
        raise ValueError(proc.stderr.decode("utf8", "replace").strip().splitlines()[:1][0]
                         if proc.stderr.strip() else "无法读取后台任务。")
    return json.loads(proc.stdout)


STATES = {"running": "运行中", "needs_input": "待审批", "awaiting_approval": "待审批",
          "awaiting_user": "待输入", "reconnecting": "重连中", "turn_ended": "待验收",
          "interrupted": "已中断", "cancelled": "已取消", "incomplete": "未完成"}


def state(row):
    key = row["state"]
    if key in ("running", "needs_input") and not row["active"]:
        return "待核对"
    if key == "running":
        key = row.get("phase") if row.get("phase") in STATES else key
    return STATES.get(key, key)


def elapsed(row):
    ms = row.get("duration_ms")
    if row["active"] and row.get("started"):
        start = datetime.fromisoformat(row["started"].replace("Z", "+00:00"))
        ms = (datetime.now(timezone.utc) - start).total_seconds() * 1000
    if ms is None:
        return "—"
    h, rest = divmod(max(0, int(ms / 1000)), 3600)
    return f"{h:02}:{rest // 60:02}:{rest % 60:02}"


def details(row):
    lines = [row.get("cwd", ""), f"{row.get('backend', '')}  {row.get('model', '')}",
             f"任务  {row['run_id']}    会话  {row.get('session_id', '—')}"]
    if row.get("user_intervened"):
        lines.append("本轮包含其他输入，请核对原会话。")
    for key, name in (("requested_model", "请求模型"), ("actual_model", "回复模型"),
                      ("tools", "工具调用"), ("failed_tools", "失败工具"), ("reason", "结束原因"), ("error", "错误")):
        if row.get(key) is not None:
            lines.append(f"{name}  {row[key]}")
    if not row["active"]:
        if not row.get("actual_model"):
            lines.append("助手未报告实际回复模型。")
        lines.append("差异路径  " + ("、".join(row.get("changed_files") or []) or "未报告"))
        labels = {"observed": "已发现", "failed": "失败", "exit_zero": "退出码 0", "tool_completed": "工具已结束"}
        tests = [f"{t['runner']}（{labels.get(t['status'], '未知')}）" for t in row.get("tests") or []]
        lines.append("测试命令  " + ("、".join(tests) or "未识别") + "，请独立验收。")
        if row.get("evidence_truncated"):
            lines.append("路径或测试记录较多，仅显示部分。")
    if row.get("summary"):
        title = "回复摘要（已截断）" if row.get("summary_truncated") else "回复摘要"
        lines.append(f"{title}\n{row['summary']}")
    return "\n".join(lines)
