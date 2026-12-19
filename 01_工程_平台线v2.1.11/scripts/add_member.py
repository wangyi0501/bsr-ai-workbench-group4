#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
新增账号（v2.0 / FR-201）
用法：
    python scripts/add_member.py --name "张三" --role "观察员" [--projects P01,P02] [--pin 123456]
    python scripts/add_member.py --list
规则：
    1. 新账号一律 must_change_pin=1，首次登录必须改口令（存量六人不置，勿打扰验收）
    2. 不给 --pin 则随机生成 6 位临时口令，只打印一次，不落盘
    3. 编号沿用既有体系：平台 M<序号>，登录标识 HT-<岗位字母>-<序号>
    4. 开户动作落审计（谁开的、什么身份、给了哪些项目范围）
"""
import argparse
import os
import random
import secrets
import sqlite3
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "app"))


def _next_ids(con):
    rows = con.execute("SELECT member_id, login_sn FROM team_members").fetchall()
    nums = []
    for r in rows:
        mid = str(r["member_id"] or "")
        if mid.startswith("M") and mid[1:].isdigit():
            nums.append(int(mid[1:]))
    n = (max(nums) + 1) if nums else 1
    return f"M{n}", n


def create(name, role="组员", projects="", pin=None, role_code="member", actor="傅钰"):
    """建一个账号，返回 (member_id, login_sn, 临时口令)。"""
    import store
    import auth

    con = sqlite3.connect(store.DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    mid, n = _next_ids(con)
    letter = chr(ord("A") + (n - 1) % 26)
    sn = f"HT-{letter}-{n:02d}"
    pin = pin or f"{random.randint(100000, 999999)}"
    salt = secrets.token_hex(8)
    con.execute(
        "INSERT INTO team_members(member_id,name,group_key,role,color,seat,joined_at,"
        "last_seen,login_sn,pin_hash,pin_set_at,pin_fail,login_count,"
        "role_code,scope_projects,status,must_change_pin) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,0,0,?,?,'active',1)",
        (mid, name, role, role, "#4b5563", "", auth.now(), "",
         sn, f"{salt}${auth._hash(pin, salt)}", auth.now(), role_code, projects or ""))
    con.commit()
    con.close()

    auth.audit(actor, "新建账号", f"team_members/{mid}",
               f"{sn}｜{name}｜{role}｜范围={projects or '全部'}｜首登强制改密",
               member_id="M1", actor_sn="HT-A-01", ip="local", authed=1,
               obj_table="team_members", obj_pk=f'{{"member_id": "{mid}"}}',
               old=None,
               new={"member_id": mid, "name": name, "login_sn": sn,
                    "role_code": role_code, "scope_projects": projects or "",
                    "status": "active", "must_change_pin": 1})
    return mid, sn, pin


def listing():
    import store
    con = sqlite3.connect(store.DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    out = []
    for r in con.execute("SELECT member_id,name,login_sn,role,role_code,scope_projects,"
                         "status,must_change_pin,last_login_at FROM team_members "
                         "ORDER BY member_id"):
        out.append(dict(r))
    con.close()
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--name")
    p.add_argument("--role", default="组员")
    p.add_argument("--projects", default="")
    p.add_argument("--pin")
    p.add_argument("--list", action="store_true")
    a = p.parse_args()

    if a.list:
        for r in listing():
            flag = " 需改密" if r["must_change_pin"] else ""
            print(f"  {r['member_id']:<4} {r['login_sn']:<10} {r['name']:<4} "
                  f"{r['role']:<14} 范围={r['scope_projects'] or '全部':<8} "
                  f"{r['status']:<7}{flag}")
        sys.exit(0)

    if not a.name:
        print("请给 --name"); sys.exit(1)
    mid, sn, pin = create(a.name, a.role, a.projects, a.pin)
    print(f"已开户：{mid}｜{sn}｜{a.name}")
    print(f"临时口令：{pin}　（仅本次显示，首次登录须改）")
