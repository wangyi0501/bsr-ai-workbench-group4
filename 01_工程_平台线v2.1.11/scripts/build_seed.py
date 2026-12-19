#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
黑桃组 · 救援机构 AI 工作台 · 种子库构建与契约自检
用法：python build_seed.py
作用：
  1. 执行 contract/schema_v1.0.sql 建库
  2. 从 02_数据/00_原始只读/ 导入 7 张业务表（按契约定去重规则）
  3. 知识库正文从 05 目录 md 读取，4 份专业资料建索引卡片
  4. 输出契约自检报告：行数基准 + 关键值抽查
不改动任何原始文件（只读）。
"""
import csv, json, os, sqlite3, sys, io
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # 01_工程
ROOT = os.path.dirname(BASE)                                          # 交付包根
RAW  = os.path.join(ROOT, "02_数据", "00_原始只读")
DATA = os.path.join(BASE, "data")                                     # 与王丹方案一致
DB   = os.path.join(DATA, "workbench.db")
DOCS = os.path.join(DATA, "资料")                                      # 资料附件卷宗
SQL  = os.path.join(BASE, "contract", "schema_v1.0.sql")
KB_DIR = RAW

def _guard_existing():
    """拒绝在已有数据库上静默重建。

    2026-11-01 20:33 的真事：误把本脚本当 --help 跑了一次，主库被整体重建，
    26 条任务掉到 8 条、team_members 六人 SN 整表消失，靠 19:40 的快照才救回来。
    这种脚本不该「双击就跑、跑完才发现数据没了」。所以：
      · 库已存在时默认退出，不动任何东西
      · 真要重建，必须显式 --force，且自动把旧库改名备份
    """
    import shutil, time
    if not os.path.exists(DB):
        return
    if "--force" not in sys.argv:
        size = os.path.getsize(DB)
        print("=" * 60)
        print("已存在数据库，本脚本会整库重建，已中止。")
        print(f"  库文件  {DB}  ({size/1024:.0f} KB)")
        print("")
        print("  只是想启动服务？  →  python app/server.py")
        print("  只是想自检产品？  →  python scripts/final_test.py")
        print("  确实要重建？      →  python scripts/build_seed.py --force")
        print("                      （旧库会自动改名 workbench.db.before_reseed_时间戳 保留）")
        print("=" * 60)
        sys.exit(2)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    bak = DB + ".before_reseed_" + stamp
    shutil.copy2(DB, bak)
    print(f"  [guard] 旧库已备份 → {os.path.basename(bak)}")


def read_csv(name):
    p = os.path.join(RAW, name)
    if not os.path.exists(p):
        print(f"  ! 缺少文件 {name}")
        return []
    with open(p, "r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def val(row, key, default=None):
    v = row.get(key)
    if v is None: return default
    v = v.strip()
    return v if v != "" else None      # 空值一律 NULL，符合契约规则 3

def latest_by_pk(rows, pk):
    """按业务主键去重，取 updated_at 最大；同时刻不同值记冲突"""
    best, conflicts = {}, []
    for r in rows:
        k = val(r, pk)
        if not k: continue
        ts = val(r, "updated_at") or ""
        if k not in best or ts > (val(best[k], "updated_at") or ""):
            best[k] = r
        elif ts == (val(best[k], "updated_at") or ""):
            conflicts.append(k)
    return best, conflicts

def main():
    _guard_existing()
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    if os.path.exists(DB):
        os.remove(DB)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    print("=" * 62)
    print("黑桃组 · 种子库构建  ", datetime.now().strftime("%Y-%m-%d %H:%M"))
    print("=" * 62)

    # 1) 建表
    with open(SQL, "r", encoding="utf-8") as f:
        cur.executescript(f.read())
    print("[1] 建表完成")

    # 2) projects
    n_proj = 0
    for r in read_csv("01_项目.csv"):
        n_proj += 1
        cur.execute("""INSERT OR REPLACE INTO projects
          (project_id,name,goal,start_date,due_date,status,is_demo)
          VALUES (?,?,?,?,?,?,?)""",
          (val(r,"project_id"), val(r,"名称"), val(r,"目标"),
           val(r,"开始日期"), val(r,"截止日期"), val(r,"状态"),
           1 if val(r,"is_demo") in ("True","true","1") else 0))
    print(f"[2] projects  {n_proj} 行")

    # 3) tasks —— 按 task_id 取 updated_at 最新
    trows = read_csv("02_任务_含重复与缺失.csv")
    tbest, tconf = latest_by_pk(trows, "task_id")
    for k, r in tbest.items():
        cur.execute("""INSERT OR REPLACE INTO tasks
          (task_id,project_id,title,owner,due_date,priority,status,updated_at,is_demo)
          VALUES (?,?,?,?,?,?,?,?,?)""",
          (k, val(r,"project_id"), val(r,"标题"), val(r,"负责人"),
           val(r,"截止日期"), val(r,"优先级"), val(r,"状态"),
           val(r,"updated_at"),
           1 if val(r,"is_demo") in ("True","true","1") else 0))
    print(f"[3] tasks     {len(tbest)} 条（原 {len(trows)} 行，去重 {len(trows)-len(tbest)} 行，冲突 {len(tconf)}）")

    # 4) materials —— 按 material_id 取 updated_at 最新
    mrows = read_csv("01_物资台账_含更新.csv")
    mbest, mconf = latest_by_pk(mrows, "material_id")
    for k, r in mbest.items():
        cur.execute("""INSERT OR REPLACE INTO materials
          (material_id,name,category,qty,unit,status,location,owner,check_date,updated_at,is_demo)
          VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
          (k, val(r,"名称"), val(r,"类别"), float(val(r,"数量") or 0), val(r,"单位"),
           val(r,"状态"), val(r,"库位"), val(r,"责任人"), val(r,"盘点日期"),
           val(r,"updated_at"),
           1 if val(r,"is_demo") in ("True","true","1") else 0))
    print(f"[4] materials {len(mbest)} 个 ID（原 {len(mrows)} 行，去重 {len(mrows)-len(mbest)} 行）")

    # 5) logs
    for r in read_csv("03_工作日志.csv"):
        cur.execute("""INSERT OR REPLACE INTO logs
          (log_id,log_date,project_id,task_id,content,evidence_id,status,is_demo)
          VALUES (?,?,?,?,?,?,?,?)""",
          (val(r,"log_id"), val(r,"日期"), val(r,"project_id"), val(r,"task_id"),
           val(r,"工作内容"), val(r,"证据ID"), val(r,"状态"),
           1 if val(r,"is_demo") in ("True","true","1") else 0))

    # 6) resources
    for r in read_csv("04_资料索引.csv"):
        cur.execute("""INSERT OR REPLACE INTO resources
          (resource_id,project_id,title,body,source,is_demo)
          VALUES (?,?,?,?,?,?)""",
          (val(r,"resource_id"), val(r,"project_id"), val(r,"标题"),
           val(r,"正文"), val(r,"来源"),
           1 if val(r,"is_demo") in ("True","true","1") else 0))

    # 7) members
    for r in read_csv("02_模拟队员名册.csv"):
        cur.execute("""INSERT OR REPLACE INTO members
          (member_id,name_code,duty_role,training_intent,device_ready,is_demo)
          VALUES (?,?,?,?,?,?)""",
          (val(r,"member_id"), val(r,"姓名代号"), val(r,"队务角色"),
           val(r,"培训意向"), val(r,"设备准备"),
           1 if val(r,"is_demo") in ("True","true","1") else 0))
    print(f"[5] logs/resources/members 导入完成")

    # 8) knowledge —— 队务知识 7 版本，正文从 md 读
    for r in read_csv("00_知识索引.csv"):
        kid, ver = val(r,"knowledge_id"), val(r,"version")
        fn = val(r,"文件名")
        body, pages, dtype, lang, path = None, None, "队务知识", "zh", None
        if fn:
            fp = os.path.join(KB_DIR, fn)
            if os.path.exists(fp):
                with open(fp, "r", encoding="utf-8") as kf:
                    body = kf.read()
                path = f"02_数据/00_原始只读/{fn}"
        cur.execute("""INSERT OR REPLACE INTO knowledge
          (knowledge_id,version,title,category,version_status,update_date,file_name,
           source,doc_type,lang,pages,file_path,body,is_demo)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (kid, ver, val(r,"标题"), val(r,"分类"), val(r,"版本状态"), val(r,"更新日期"),
           fn, val(r,"来源"), dtype, lang, pages, path, body,
           1 if val(r,"is_demo") in ("True","true","1") else 0))

    # 专业资料 4 份（索引卡片，正文不入库，符合契约：PDF 全文检索为选做）
    pro = [
        ("SPHERE", "v2018", "Sphere Handbook 2018（英文版）", "专业资料", "当前有效",
         "2018-11-01", "Sphere-Handbook-2018-EN.pdf", "Sphere Association", "专业资料", "en", 458, 0),
        ("SPHERE", "v2018-zh", "环球计划 2018（中文版）", "专业资料", "当前有效",
         "2018-11-01", "环球计划2018中文版最终版.pdf", "Sphere Association", "专业资料", "zh", 453, 0),
        ("CHS", "v2024", "Core Humanitarian Standard 2024（英文版）", "专业资料", "当前有效",
         "2024-01-01", "ENG_CHS_2024.pdf", "CHS Alliance", "专业资料", "en", 20, 0),
        ("SPHERE-JSON", "v2", "Sphere 双语结构化数据 v2", "专业资料", "当前有效",
         "2024-01-01", "sphere_bilingual_final_v2.json", "Sphere Association", "专业资料", "bilingual", None, 0),
    ]
    for kid, ver, title, cat, vs, ud, fn, src, dtype, lang, pages, demo in pro:
        cur.execute("""INSERT OR REPLACE INTO knowledge
          (knowledge_id,version,title,category,version_status,update_date,file_name,
           source,doc_type,lang,pages,file_path,body,is_demo)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (kid, ver, title, cat, vs, ud, fn, src, dtype, lang, pages,
           f"02_数据/00_原始只读/{fn}", None, demo))

    # 9) 资料卷宗：把队务知识正文复制进 data/资料/，备份时与数据库一起打包
    import shutil
    os.makedirs(DOCS, exist_ok=True)
    n_doc = 0
    for name in os.listdir(RAW):
        if name.startswith("KB") and name.endswith(".md"):
            shutil.copy2(os.path.join(RAW, name), os.path.join(DOCS, name))
            n_doc += 1
    print(f"[6] data/资料 收入 {n_doc} 份队务知识正文（专业 PDF 28M 留只读源，不入备份）")

    # 10) 初始化标记
    cur.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('init_done','1')")
    cur.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('sample_seeded','1')")
    cur.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('sample_cleared','0')")
    cur.execute("INSERT OR REPLACE INTO app_meta(key,value) VALUES('seeded_at',?)",
                (datetime.now().strftime("%Y-%m-%dT%H:%M:%S+08:00"),))
    con.commit()

    # ---------- 契约自检 ----------
    print("=" * 62)
    print("契约自检（基准：项目2 任务8 日志6 资料4 知识版本7 物资10）")
    print("=" * 62)
    checks = []
    def chk(label, sql, expect):
        got = cur.execute(sql).fetchone()[0]
        ok = (got == expect)
        checks.append((label, got, expect, ok))
        print(f"  {'OK ' if ok else 'FAIL'}  {label:<26} 实际={got:<6} 期望={expect}")

    chk("项目数", "SELECT COUNT(*) FROM projects", 2)
    chk("任务数", "SELECT COUNT(*) FROM tasks", 8)
    chk("日志数", "SELECT COUNT(*) FROM logs", 6)
    chk("资料数", "SELECT COUNT(*) FROM resources", 4)
    chk("知识版本数", "SELECT COUNT(*) FROM knowledge WHERE doc_type='队务知识'", 7)
    chk("知识逻辑ID数", "SELECT COUNT(DISTINCT knowledge_id) FROM knowledge WHERE doc_type='队务知识'", 6)
    chk("物资ID数", "SELECT COUNT(*) FROM materials", 10)
    chk("队员数", "SELECT COUNT(*) FROM members", 12)
    chk("专业资料份数", "SELECT COUNT(*) FROM knowledge WHERE doc_type='专业资料'", 4)

    print("-" * 62)
    print("关键值抽查")
    m03 = cur.execute("SELECT qty,unit,updated_at FROM materials WHERE material_id='M03'").fetchone()
    print(f"  M03 对讲机   = {m03['qty']} {m03['unit']}  (期望 6 台)  updated_at={m03['updated_at']}")
    k02 = cur.execute("SELECT status,due_date,updated_at FROM tasks WHERE task_id='K02'").fetchone()
    print(f"  K02 整理参训需求 = {k02['status']} / 截止 {k02['due_date']}  (期望 进行中 / 2026-10-30)")
    k05 = cur.execute("SELECT owner,due_date,status FROM tasks WHERE task_id='K05'").fetchone()
    print(f"  K05 确认教室设备 = owner={k05['owner']!r} due={k05['due_date']!r} 状态={k05['status']}  (期望 NULL / NULL / 待确认)")
    m07 = cur.execute("SELECT owner,status FROM materials WHERE material_id='M07'").fetchone()
    print(f"  M07 绳包     = owner={m07['owner']!r} 状态={m07['status']}  (期望 NULL / 待检)")
    pend = cur.execute("SELECT GROUP_CONCAT(material_id) FROM materials WHERE status='待检'").fetchone()[0]
    print(f"  待检物资     = {pend}  (期望 M04,M07)")
    kb02 = cur.execute("SELECT version,version_status FROM knowledge WHERE knowledge_id='KB02' ORDER BY version").fetchall()
    print(f"  KB02 版本    = " + ", ".join(f"{r['version']}({r['version_status']})" for r in kb02) + "  (期望 v1历史 / v2当前有效)")
    hit = cur.execute("SELECT COUNT(*) FROM knowledge WHERE knowledge_id='KB02' AND version='v2' AND body LIKE '%先登记%'").fetchone()[0]
    print(f"  KB-T02 判定  = v2 正文含「先登记」→ {'命中' if hit else '未命中'}  (期望 命中)")
    hit1 = cur.execute("SELECT COUNT(*) FROM knowledge WHERE knowledge_id='KB02' AND version='v1' AND body LIKE '%先登记%'").fetchone()[0]
    print(f"  v1 反证      = v1 正文含「先登记」→ {'命中（异常）' if hit1 else '未命中（正确）'}  (期望 未命中)")

    print("-" * 62)
    bad = [c for c in checks if not c[3]]
    if bad:
        print(f"结果：{len(checks)-len(bad)}/{len(checks)} 通过，{len(bad)} 项不符 —— 契约需修正")
    else:
        print(f"结果：{len(checks)}/{len(checks)} 全部通过，契约可用")
    print(f"数据库：{DB}")
    con.close()
    return 0 if not bad else 1

if __name__ == "__main__":
    sys.exit(main())
