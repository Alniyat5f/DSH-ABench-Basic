#!/bin/bash
# 分级题评测：模型 × 题 × 遍，独立沙箱，记录 token；N_PARALLEL>1 时题级并行（每题遍内串行）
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
NP="${N_PARALLEL:-1}"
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

run_qid() {
  local QID="$1"
  local TASK M_IDX Q_IDX FP SP TASK_FINAL WS R
  TASK=$("$PYTHON" - <<EOF
import json
items = json.load(open("$QF"))
q = next(x for x in items if x["id"] == "$QID")
print(q["task"])
EOF
)
  M_IDX=$("$PYTHON" - <<EOF
print(sum(ord(c) for c in "$MODEL") % 50)
EOF
)
  Q_IDX=$("$PYTHON" - <<EOF
import json
items = json.load(open("$QF"))
print(next(i for i, x in enumerate(items) if x["id"] == "$QID") % 50)
EOF
)
  FP=$((21000 + M_IDX*100 + Q_IDX*2))
  SP=$((FP+1))
  TASK_FINAL="$TASK"
  if echo "$TASK" | grep -q "127.0.0.1:18737"; then
    TASK_FINAL=$(echo "$TASK" | sed "s|127.0.0.1:18737|127.0.0.1:$FP|g")
  fi
  for R in $(seq 0 $((REPEATS-1))); do
    WS="$RES/sandbox/${MODEL}_${QID}_r${R}"
    if [ "${SKIP_EXISTING:-0}" = "1" ] && [ -f "$WS/score.txt" ]; then
      echo "[$(date +%H:%M:%S)] === skip existing $MODEL $QID 遍$R ==="
      continue
    fi
    echo "[$(date +%H:%M:%S)] === $MODEL $QID 遍$R (并发 $NP) ==="
    "$PYTHON" "$RUNNER/setup_sandbox.py" "$QF" "$QID" "$WS" || { echo "沙箱失败"; continue; }
    "$PYTHON" "$RUNNER/mock_server.py" "$QF" "$QID" $FP $SP > "$WS/mock.log" 2>&1 &
    local MOCK_PID=$!
    sleep 1
    rm -f "$WS/LOOP_DETECTED"
    ( cd "$WS" && eval "$ENV_EXPORT" && export DEEPSEEK_SEARCH_BASE_URL="http://127.0.0.1:$SP/v1" && timeout "${EVAL_TIMEOUT_S:-9000}" dsh --profile headless $PATCH_ARGS "$TASK_FINAL" > dsh.log 2>&1 ) &
    local DSH_WRAP=$!
    "$PYTHON" "$RUNNER/loop_guard.py" "$WS" "$DSH_WRAP" "${LOOP_GUARD_N:-10}" 10 &
    local GUARD_PID=$!
    wait $DSH_WRAP
    local DSH_RC=$?
    kill $GUARD_PID 2>/dev/null
    if [ -f "$WS/LOOP_DETECTED" ]; then
      echo "[$(date +%H:%M:%S)] LOOP_DETECTED: $(cut -f1,2 "$WS/LOOP_DETECTED" | tr '\t' ' ')"
    fi
    kill $MOCK_PID 2>/dev/null
    SESSION_DIR=$(ls -d ~/.dsh/sessions/--$(echo "$WS" | sed 's|/|-|g' | sed 's|^-||')--/session-*/ 2>/dev/null | head -1)
    VERDICT=$("$PYTHON" "$RUNNER/verify.py" "$QID" "$WS" "${SESSION_DIR%/}" "$QF" 2>/dev/null || echo '{"points":0,"total":100,"details":[{"desc":"verify 异常","points":0,"pass":false,"note":"verify.py 崩溃"}]}')
    POINTS=$(echo "$VERDICT" | "$PYTHON" -c "import json,sys; print(json.load(sys.stdin)['points'])" 2>/dev/null || echo 0)
    echo "$POINTS" > "$WS/score.txt"
    echo "[$(date +%H:%M:%S)] $MODEL $QID 遍$R 得分: $POINTS/100 (dsh_rc=$DSH_RC)"
    echo "$VERDICT" > "$WS/verdict.json"
  done
}
export -f run_qid
export QF RUNNER RES MODEL REPEATS NP PYTHON PATCH_ARGS ENV_EXPORT

echo "$QIDS" | tr ' ' '\n' | xargs -P "$NP" -I{} bash -c 'run_qid "$@"' _ {}

TOTAL_ALL=$("$PYTHON" - <<EOF
import glob, os
s = 0
for f in glob.glob("$RES/sandbox/${MODEL}_*_r*/score.txt"):
    try: s += int(open(f).read().strip())
    except: pass
print(s)
EOF
)
echo "[$(date +%H:%M:%S)] $MODEL 总分: $TOTAL_ALL"
