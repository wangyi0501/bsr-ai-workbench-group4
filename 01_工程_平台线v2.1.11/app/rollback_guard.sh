#!/bin/bash
# =============================================================
# 黑桃组 · 登录鉴权网关 一键回滚
# 用法：bash rollback_guard.sh          （会问一次确认）
#       bash rollback_guard.sh -y       （不问，直接回）
#
# 回滚做的事：
#   1. 停掉网关进程
#   2. 确认原服务 :8765 仍然活着、还能正常取数
#   3. 校验网关端口确实已释放
#   4. 写一条回滚记录
#
# 回滚**不会**做的事：
#   × 不删数据、不动数据库
#   × 不改原服务文件
#   → guard_account / guard_session / guard_audit 三张表原样保留，
#     下次再部署时登录记录和历史审计都还在，不用重来
# =============================================================
set -u

LISTEN=${LISTEN:-8770}
UPSTREAM=${UPSTREAM:-127.0.0.1:8765}
HERE="$(cd "$(dirname "$0")" && pwd)"
PIDF="$HERE/../data/guard.pid"
REC="$HERE/../data/guard_deploy.log"

say() { printf '%s\n' "$*"; }
hr()  { printf '%s\n' "------------------------------------------------------------"; }

PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done
[ -z "$PY" ] && { say "✗ 找不到 python3"; exit 1; }

say "============================================================"
say " 黑桃组 · 登录鉴权网关 回滚"
say " $(date '+%Y-%m-%d %H:%M:%S')"
say "============================================================"

YES=0
for a in "$@"; do [ "$a" = "-y" ] && YES=1; done
if [ "$YES" = "0" ]; then
  say "这会停掉网关，全组需要改回旧地址 http://<IP>:${UPSTREAM##*:}"
  printf '确认回滚？[y/N] '
  read -r ans
  case "$ans" in y|Y|yes|YES) ;; *) say "已取消，什么都没做。"; exit 0 ;; esac
fi

# ---------- 1. 停进程 ----------
hr
say "【1/4】停止网关"
STOPPED=0

if [ -f "$PIDF" ]; then
  P=$(cat "$PIDF" 2>/dev/null | tr -d ' \n')
  if [ -n "${P:-}" ] && kill -0 "$P" 2>/dev/null; then
    kill "$P" 2>/dev/null
    for i in 1 2 3 4 5 6 7 8 9 10; do kill -0 "$P" 2>/dev/null || break; sleep 0.3; done
    kill -0 "$P" 2>/dev/null && kill -9 "$P" 2>/dev/null
    say "  已停止 PID $P"
    STOPPED=1
  else
    say "  PID 文件里的进程已不在（$P）"
  fi
  rm -f "$PIDF"
fi

# PID 文件丢了也能按命令行找回来
if [ "$STOPPED" = "0" ]; then
  LEFT=$(pgrep -f "guard.py --listen $LISTEN" 2>/dev/null || true)
  if [ -n "${LEFT:-}" ]; then
    for P in $LEFT; do kill "$P" 2>/dev/null; say "  已停止 PID $P（按命令行找到的）"; STOPPED=1; done
    sleep 1
  fi
fi
[ "$STOPPED" = "0" ] && say "  没有找到运行中的网关（可能本来就没起）"

# ---------- 2. 端口确已释放 ----------
hr
say "【2/4】确认网关端口 $LISTEN 已释放"
if "$PY" - 127.0.0.1 "$LISTEN" <<'EOF'
import socket,sys
s=socket.socket(); s.settimeout(1.2)
sys.exit(0 if s.connect_ex((sys.argv[1], int(sys.argv[2])))==0 else 1)
EOF
then
  say "  ✗ 端口 $LISTEN 仍被占用 —— 可能还有进程，手动查： lsof -i :$LISTEN"
else
  say "  ✓ 端口 $LISTEN 已释放"
fi

# ---------- 3. 原服务必须还活着 ----------
hr
say "【3/4】确认原服务 $UPSTREAM 正常"
UPH=${UPSTREAM%:*}; UPP=${UPSTREAM##*:}
ALIVE=$("$PY" - "$UPH" "$UPP" <<'EOF'
import http.client, json, sys
h,p=sys.argv[1],int(sys.argv[2])
try:
    c=http.client.HTTPConnection(h,p,timeout=6)
    c.request("GET","/api/team",headers={"X-WB-Member":"M1"})
    r=c.getresponse(); d=r.read(); c.close()
    ok = r.status==200
    n=len(json.loads(d).get("members",[])) if ok else 0
    print(("OK %d"%n) if ok else ("BAD %d"%r.status))
except Exception as e:
    print("BAD "+type(e).__name__)
EOF
)
case "$ALIVE" in
  OK*) say "  ✓ 原服务正常，返回 $ALIVE" ;;
  *)   say "  ✗ 原服务异常：$ALIVE"
       say "    ⚠ 立刻手动检查原服务进程，别等！原服务是唯一数据入口。" ;;
esac

# ---------- 4. 记录 ----------
{
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] ROLLBACK ok  stopped=$STOPPED upstream=$UPSTREAM alive=$ALIVE"
} >> "$REC"

hr
IP=$(ipconfig getifaddr en0 2>/dev/null || hostname -I 2>/dev/null | awk '{print $1}' || echo "本机IP")
say ""
say "✅ 回滚完成"
say ""
say "  全组改用回    http://$IP:$UPP"
say "  网关已下线    :$LISTEN 不再监听"
say ""
say "  数据没动：guard_account / guard_session / guard_audit 保留"
say "  想再开起来    bash deploy_guard.sh"
say "============================================================"
