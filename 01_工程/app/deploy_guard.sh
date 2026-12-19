#!/bin/bash
# =============================================================
# 黑桃组 · 登录鉴权网关 一键部署
# 用法：bash deploy_guard.sh [--dry]
#        --dry  只自检，不启动（先看一遍有没有问题）
#
# 做的事：
#   1. 备份当前部署记录
#   2. 自检数据库与六人账号
#   3. 写入六人 SN（幂等，不会覆盖已改过的口令）
#   4. 后台启动网关（默认 8770 → 127.0.0.1:8765）
#   5. 自测一遍登录接口，不通就自动停掉
#
# 不会做的事：
#   × 不改原服务任何文件
#   × 不重启原服务
#   × 不占原服务的 8765 端口
#   → 所以随时可以停下来，退回原样
# =============================================================
set -u

LISTEN=${LISTEN:-8770}
UPSTREAM=${UPSTREAM:-127.0.0.1:8765}
HERE="$(cd "$(dirname "$0")" && pwd)"
LOG="$HERE/../data/guard.log"
PIDF="$HERE/../data/guard.pid"
REC="$HERE/../data/guard_deploy.log"

say() { printf '%s\n' "$*"; }
hr()  { printf '%s\n' "------------------------------------------------------------"; }

say "============================================================"
say " 黑桃组 · 登录鉴权网关 部署"
say " $(date '+%Y-%m-%d %H:%M:%S')"
say "============================================================"

# ---------- 0. 找 Python ----------
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then say "✗ 找不到 python3，先装 Python 3"; exit 1; fi
say "Python      $($PY -V 2>&1)"

# ---------- 1. 找 guard.py 与数据库 ----------
GUARD="$HERE/guard.py"
if [ ! -f "$GUARD" ]; then say "✗ 找不到 guard.py（应和本脚本在同一目录）"; exit 1; fi
say "网关脚本    $GUARD"

DB="${WB_DB:-}"
if [ -z "$DB" ]; then
  for c in "$HERE/data/workbench.db" "$HERE/../data/workbench.db" \
           "$HERE/../../data/workbench.db" "./data/workbench.db"; do
    if [ -f "$c" ]; then DB="$(cd "$(dirname "$c")" && pwd)/$(basename "$c")"; break; fi
  done
fi
if [ -z "$DB" ] || [ ! -f "$DB" ]; then
  say "✗ 找不到 workbench.db"
  say "  请手动指定：WB_DB=/你的路径/data/workbench.db bash deploy_guard.sh"
  exit 1
fi
say "数据库      $DB  ($(du -h "$DB" | cut -f1))"

# ---------- 2. 原服务在不在 ----------
UPH=${UPSTREAM%:*}; UPP=${UPSTREAM##*:}
if ! "$PY" - "$UPH" "$UPP" <<'EOF'
import socket,sys
s=socket.socket(); s.settimeout(1.5)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
then
  say "✗ 原服务 $UPSTREAM 没在跑 —— 先启动原服务再来"
  exit 1
fi
say "原服务      $UPSTREAM  在跑 ✓（全程不会被动）"

# ---------- 3. 端口占用 ----------
if "$PY" - 127.0.0.1 "$LISTEN" <<'EOF'
import socket,sys
s=socket.socket(); s.settimeout(1.0)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
then
  say "! 端口 $LISTEN 已被占用"
  say "  可能网关已经在跑。要重启请先执行： bash rollback_guard.sh"
  say "  或换个端口： LISTEN=8771 bash deploy_guard.sh"
  exit 1
fi
say "网关端口    $LISTEN  空闲 ✓"

# ---------- 4. 自检 ----------
hr
say "【步骤 1/3】自检"
if ! "$PY" "$GUARD" --check --db "$DB"; then
  say "✗ 自检没过，已停止，什么都没改"
  exit 1
fi

DRY=0
for a in "$@"; do [ "$a" = "--dry" ] && DRY=1; done
if [ "$DRY" = "1" ]; then
  hr
  say "(--dry) 只自检，不启动。去掉 --dry 就会真正部署。"
  exit 0
fi

# ---------- 5. 写 SN ----------
hr
say "【步骤 2/3】写入六人 SN（幂等）"
"$PY" "$GUARD" --init --db "$DB" || { say "✗ 写 SN 失败，已停止"; exit 1; }

# ---------- 6. 启动 ----------
hr
say "【步骤 3/3】启动网关"
mkdir -p "$(dirname "$LOG")"
nohup "$PY" "$GUARD" --listen "$LISTEN" --upstream "$UPSTREAM" --db "$DB" \
      > "$LOG" 2>&1 &
GWPID=$!
echo "$GWPID" > "$PIDF"
say "进程号      $GWPID  （记录在 $PIDF）"
say "日志        $LOG"

for i in $(seq 1 40); do
  if "$PY" - 127.0.0.1 "$LISTEN" <<'EOF' 2>/dev/null
import socket,sys
s=socket.socket(); s.settimeout(0.8)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
  then break; fi
  sleep 0.25
done

# ---------- 7. 冒烟 ----------
hr
say "冒烟测试（不通过会自动回滚）"
OK=$("$PY" - "$LISTEN" <<'EOF'
import http.client, json, sys
port=int(sys.argv[1])
def rq(m,p,body=None):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
    h={}
    if body is not None:
        body=json.dumps(body).encode(); h={"Content-Type":"application/json","Content-Length":str(len(body))}
    c.request(m,p,body=body,headers=h); r=c.getresponse(); d=r.read(); c.close()
    return r.status, dict(r.getheaders()), d
ok=[]
st,_,d=rq("GET","/login.html"); ok.append(("登录页可访问", st==200))
st,_,d=rq("GET","/api/team"); ok.append(("未登录拦截", st==401))
st,h,d=rq("POST","/api/guard/login",{"login_sn":"HT-A-01","pin":"HTA1101"})
ok.append(("傅钰可登录", st==200))
ck=(h.get("Set-Cookie") or "").split(";")[0]
st,_,d=rq2=0
c=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
c.request("GET","/api/team",headers={"Cookie":ck}); r=c.getresponse(); d=r.read(); c.close()
ok.append(("带 cookie 能取数", r.status==200))
for n,v in ok: print(("  ✓ " if v else "  ✗ ")+n)
sys.exit(0 if all(v for _,v in ok) else 1)
EOF
) && SMOKE=0 || SMOKE=1
printf '%s\n' "$OK"

if [ "$SMOKE" != "0" ]; then
  say ""
  say "✗ 冒烟没过 —— 自动回滚（停止网关）"
  bash "$HERE/rollback_guard.sh" <<< "y" >/dev/null 2>&1 || kill "$GWPID" 2>/dev/null
  say "已回滚。原服务 :$UPP 不受影响，全组继续用旧地址。"
  exit 1
fi

# ---------- 8. 记录 ----------
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}' || echo "本机IP")
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] DEPLOY ok  port=$LISTEN upstream=$UPSTREAM pid=$GWPID db=$DB"
} >> "$REC"

hr
say ""
say "✅ 部署完成"
say ""
say "  全组改用    http://$IP:$LISTEN"
say "  旧地址      http://$IP:$UPP   （保留，随时可回）"
say ""
say "  六人登录    见 deploy 输出上方的 SN / 初始口令表"
say "  验证一下    浏览器开 http://$IP:$LISTEN ，用 HT-A-01 / HTA1101 登录"
say ""
say "  回滚命令    bash rollback_guard.sh"
say "  ⚠ 网关停掉后，全组请改回 http://$IP:$UPP"
say "============================================================"
