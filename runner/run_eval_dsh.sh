#!/bin/bash
# 分级题评测：模型 × 题 × 遍，独立沙箱，记录 token
# 用法: bash run_eval_dsh.sh <model> [repeats=1] [start_qid] [end_qid]
# 模型接入约定：~/.dsh/patch-<model>.yml 指定 provider/model（须已注册在 settings.yaml）
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
QF="$ROOT/questions/${QUESTIONS:-demo_set/demo_24_questions.json}"
RUNNER="$ROOT/runner"
RES="$ROOT/${RESULTS_DIR:-results}"
MODEL="${1:-a}"
REPEATS="${2:-1}"
START_Q="${3:-S01}"
END_Q="${4:-U2-02}"
PYTHON="${PYTHON:-python3}"

PATCH_ARGS="--patch ${HOME}/.dsh/patch-${MODEL}.yml"
ENV_EXPORT="export LOCAL_API_KEY=local"

mkdir -p "$RES"
QIDS=$("$PYTHON" - <<EOF
import json
items = json.load(open("$QF"))
start, end, out = False, False, []
for q in items:
    if q["id"] == "$START_Q": start = True
    if start: out.append(q["id"])
    if q["id"] == "$END_Q": break
print(" ".join(out))
EOF
)

TOTAL_ALL=0
for QID in $QIDS; do
  TASK=$("$PYTHON" - <<EOF
import json
items = json.load(open("$QF"))
q = next(x for x in items if x["id"] == "$QID")
print(q["task"])
EOF
)
  for R in $(seq 0 $((REPEATS-1))); do
    # mock 端口：模型偏移（按 MODEL 字母序哈希）+ 题偏移，防并行冲突
    M_IDX=$("$PYTHON" - <<EOF
print(sum(ord(c) for c in "$MODEL") % 50)
EOF
)
    Q_IDX=$(echo "$QID" | tr -cd 'A-Z0-9' | od -An -tu1 | awk '{print $1 % 50}')
    FP=$((21000 + M_IDX*100 + Q_IDX))
    SP=$((FP+1))
    TASK_FINAL="$TASK"
    if echo "$TASK" | grep -q "127.0.0.1:18737"; then
      TASK_FINAL=$(echo "$TASK" | sed "s|127.0.0.1:18737|127.0.0.1:$FP|g")
    fi
    WS="$RES/sandbox/${MODEL}_${QID}_r${R}"
    echo "[$(date +%H:%M:%S)] === $MODEL $QID 遍$R ==="
    "$PYTHON" "$RUNNER/setup_sandbox.py" "$QF" "$QID" "$WS" || { echo "沙箱失败"; continue; }
    "$PYTHON" "$RUNNER/mock_server.py" "$QF" "$QID" $FP $SP > "$WS/mock.log" 2>&1 &
    MOCK_PID=$!
    sleep 1
    ( cd "$WS" && eval "$ENV_EXPORT" && timeout 1500 dsh --profile headless $PATCH_ARGS "$TASK_FINAL" > dsh.log 2>&1 )
    DSH_RC=$?
    kill $MOCK_PID 2>/dev/null
    SESSION_DIR=$(ls -d ~/.dsh/sessions/--$(echo "$WS" | sed 's|/|-|g' | sed 's|^-||')--/session-*/ 2>/dev/null | head -1)
    VERDICT=$("$PYTHON" "$RUNNER/verify.py" "$QID" "$WS" "${SESSION_DIR%/}" "$QF" 2>/dev/null || echo '{"points":0,"total":100,"details":[{"desc":"verify 异常","points":0,"pass":false,"note":"verify.py 崩溃"}]}')
    POINTS=$(echo "$VERDICT" | "$PYTHON" -c "import json,sys; print(json.load(sys.stdin)['points'])" 2>/dev/null || echo 0)
    TOTAL_ALL=$((TOTAL_ALL+POINTS))
    echo "[$(date +%H:%M:%S)] $MODEL $QID 遍$R 得分: $POINTS/100 (dsh_rc=$DSH_RC)"
    echo "$VERDICT" > "$WS/verdict.json"
  done
done
echo "[$(date +%H:%M:%S)] $MODEL 总分: $TOTAL_ALL"
