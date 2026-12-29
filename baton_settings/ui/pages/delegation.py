"""Routing and waiting controls for delegated tasks."""
import tkinter as tk
from tkinter import ttk

from ... import config
from ..widgets import label


class RoutingPage(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.tabs, padding=24)
        self.orders = {
            "自动（优先已启用的 CodeBuddy）": [],
            "DeepSeek Harness → CodeBuddy": ["dsh", "codebuddy"],
            "CodeBuddy → DeepSeek Harness": ["codebuddy", "dsh"],
        }
        label(self, "默认 CLI 与调用顺序").pack(anchor="w")
        self.order = ttk.Combobox(self, values=list(self.orders), state="readonly", width=42)
        self.order.pack(anchor="w", pady=8)
        self.fallback = tk.BooleanVar(self)
        ttk.Checkbutton(self, text="默认 CLI 不可用或没有匹配模型时，自动尝试下一项",
                        variable=self.fallback).pack(anchor="w", pady=6)
        label(self, "仅限未指定助手的新任务。顺延可能使用另一账号及额度。已发送的任务不会重发。", True).pack(fill="x")
        ttk.Separator(self).pack(fill="x", pady=18)
        label(self, "模型匹配方式").pack(anchor="w")
        self.match = ttk.Combobox(self, state="readonly", width=42,
                                  values=("智能匹配（ID、名称、关键词）", "仅接受完整模型 ID"))
        self.match.pack(anchor="w", pady=8)
        label(self, "匹配到多个模型时").pack(anchor="w")
        self.ambiguity = ttk.Combobox(self, state="readonly", width=42,
                                      values=("询问用户", "优先匹配的默认模型，否则询问"))
        self.ambiguity.pack(anchor="w", pady=8)
        label(self, "未指定模型时沿用对应助手的默认设置。续聊保留原助手和会话模型。", True).pack(fill="x")

    def load(self, settings):
        policy = settings.get("routing", {})
        priority = policy.get("priority", [])
        first = priority[0] if priority else None
        self.order.current({"dsh": 1, "codebuddy": 2}.get(first, 0))
        self.fallback.set(policy.get("autoFallback", False))
        self.match.current(int(policy.get("modelMatch") == "exact"))
        self.ambiguity.current(int(policy.get("ambiguousModel") == "prefer_default"))

    def snapshot(self):
        return self.order.get(), self.fallback.get(), self.match.get(), self.ambiguity.get()

    def apply(self, settings):
        settings.setdefault("routing", {}).update(
            priority=self.orders[self.order.get()], autoFallback=self.fallback.get(),
            modelMatch=("smart", "exact")[self.match.current()],
            ambiguousModel=("ask", "prefer_default")[self.ambiguity.current()])


class WaitingPage(ttk.Frame):
    def __init__(self, app):
        super().__init__(app.tabs, padding=24)
        self.wait_fields = dict(minutes=tk.StringVar(self), progressMinutes=tk.StringVar(self),
                                autoRenew=tk.BooleanVar(self), duringApproval=tk.BooleanVar(self))
        self.wait_mode = tk.StringVar(self)
        label(self, "MCP 委派等待模式").pack(anchor="w")
        for value, title in [("silent", "静默等待（推荐） · 尽量长时间等待，收到结果后评审"),
                             ("periodic", "定期汇报 · 主助手只汇报 MCP 返回的进度"),
                             ("supervised", "自主监督 · 到达间隔后，主助手可按需只读检查工作成果"),
                             ("background", "后台委派 · 立即返回任务编号")]:
            ttk.Radiobutton(self, text=title, value=value, variable=self.wait_mode).pack(anchor="w", pady=5)
        for key, title in [("minutes", "单次阻塞等待（分钟，1–59）"),
                           ("progressMinutes", "汇报或监督间隔（分钟，1–59）")]:
            row = ttk.Frame(self)
            row.pack(anchor="w", pady=10)
            label(row, title).pack(side="left")
            spin = ttk.Spinbox(row, textvariable=self.wait_fields[key], from_=1, to=59, width=8)
            spin.pack(side="left", padx=12)
            if key == "progressMinutes":
                self.progress_spin = spin
        self.wait_mode.trace_add("write", self.sync_wait_mode)
        for key, title in [("autoRenew", "超时后自动续等"), ("duringApproval", "本机弹窗审批期间继续等待")]:
            ttk.Checkbutton(self, text=title, variable=self.wait_fields[key]).pack(anchor="w", pady=8)
        for tip in ["MCP 单次调用最长 59 分钟。到达上限或汇报进度后，需要主助手继续调用 baton_wait。",
                    "静默模式会建议 Codex 延长外层等待。客户端仍可能提前唤醒主助手。",
                    "请在“常规与接入”检查 Codex 工具超时。空闲退出时间仅影响没有任务的宿主。"]:
            label(self, tip, True).pack(fill="x", pady=5)

    def sync_wait_mode(self, *_):
        enabled = self.wait_mode.get() in ("periodic", "supervised")
        self.progress_spin.configure(state="normal" if enabled else "disabled")
        if enabled and self.wait_fields["progressMinutes"].get() in ("", "0"):
            self.wait_fields["progressMinutes"].set("10")

    def load(self, settings):
        waiting = settings.get("waiting", {})
        for key, default in dict(minutes=59, progressMinutes=0, autoRenew=True, duringApproval=True).items():
            self.wait_fields[key].set(waiting.get(key, default))
        self.wait_mode.set(config.wait_mode(waiting))

    def snapshot(self):
        return self.wait_mode.get(), {k: v.get() for k, v in self.wait_fields.items()}

    def apply(self, settings):
        config.apply_waiting(settings, *self.snapshot())
