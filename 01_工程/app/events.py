#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 救援机构 AI 工作台 · 实时事件总线 events.py（SSE 推送）
契约版本：v1.2（实时推送新增，2026-11-02）
维护：傅钰（A / 统筹与集成）

设计原则
  1. 只用标准库（queue / secrets / threading / time），零新依赖
  2. 线程安全的进程内发布-订阅：每个 SSE 客户端一个有界队列
  3. 慢客户端队列满了就丢帧——宁可丢一条通知，也绝不阻塞写操作
  4. SSE 票据（ticket）：EventSource 发不了 Authorization 头，
     令牌又禁止进 URL，所以前端先带令牌领「一次性票据」（60 秒有效），
     再拿票据开 SSE 流。票据用完即焚，泄露了也只有 60 秒窗口。
  5. 推送内容只有「谁、改了哪张表、哪一行」的摘要，不含数据本体，
     队员看到提醒后自己刷新页面拉最新数据。
"""
import json, queue, secrets, threading, time

TICKET_TTL = 60                    # 票据有效期（秒）

_LOCK = threading.Lock()
_SUBS = {}                         # sub_id -> Queue（每条 SSE 连接一个）
_TICKETS = {}                      # ticket -> {"sn","name","exp"}，一次性


# ---------------- SSE 票据 ----------------
def issue_ticket(sn, name):
    """登录用户领一张一次性 SSE 票据。"""
    t = secrets.token_urlsafe(24)
    with _LOCK:
        now = time.time()
        for k in [k for k, v in _TICKETS.items() if v["exp"] < now]:
            _TICKETS.pop(k, None)          # 顺手清过期票据
        _TICKETS[t] = {"sn": sn, "name": name, "exp": now + TICKET_TTL}
    return t


def consume_ticket(ticket):
    """一次性消费：有效返回 (sn, name)，无效/过期返回 None。"""
    with _LOCK:
        info = _TICKETS.pop(ticket or "", None)
    if not info or info["exp"] < time.time():
        return None
    return info["sn"], info["name"]


# ---------------- 订阅与广播 ----------------
def subscribe():
    """注册一个订阅者，返回 (sub_id, Queue)。"""
    q = queue.Queue(maxsize=100)
    sub_id = secrets.token_hex(8)
    with _LOCK:
        _SUBS[sub_id] = q
    return sub_id, q


def unsubscribe(sub_id):
    with _LOCK:
        _SUBS.pop(sub_id, None)


def sub_count():
    with _LOCK:
        return len(_SUBS)


def publish(kind, **data):
    """向所有在线客户端广播一条事件摘要。

    任何异常都不往上抛——推送失败不能影响业务主流程。
    事件体示例：{"kind":"change","action":"upsert","table":"tasks",
                 "pk":{"task_id":"T01"},"by":"HT-C-03","at":"2026-11-02T09:30:00"}
    """
    evt = json.dumps({"kind": kind,
                      "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                      **data}, ensure_ascii=False, default=str)
    with _LOCK:
        subs = list(_SUBS.items())
    for _sid, q in subs:
        try:
            q.put_nowait(evt)
        except queue.Full:
            pass                            # 慢客户端丢帧，不阻塞
    return len(subs)


# ---------------- 自检 ----------------
if __name__ == "__main__":
    print("自检：票据发发 → 消费 → 订阅 → 广播")
    t = issue_ticket("HT-A-01", "傅钰")
    assert consume_ticket(t) == ("HT-A-01", "傅钰")
    assert consume_ticket(t) is None        # 一次性
    sid, q = subscribe()
    n = publish("change", action="upsert", table="tasks", pk={"task_id": "T01"}, by="HT-A-01")
    print("  广播送达", n, "个订阅者，收到：", q.get(timeout=1))
    unsubscribe(sid)
    print("✅ events.py 自检通过")
