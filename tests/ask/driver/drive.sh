#!/bin/sh
# Drive one turn of a headless session asking the record, with the Symposium skill alone. The
# session runs in the QA folder ($QA, default ~/dev/qa-ask); everything the driver keeps (answers,
# prompts, logs) stays here, out of the session's sight.
#   ./drive.sh <run-name> <turn-number> <prompt-file>
# Every turn runs on the model MODEL names (default claude-sonnet-5-5).
# The first turn clears ~/.symposium-symposium (leaving its .rehearsal marker) and the QA folder's
# project memory, and creates the session; later turns resume it.
# RUNS is where the runs are kept (default runs/ beside this script).
# After each turn the run's folder is copied to runs/<run>/rundir, and check_ask.py --partial
# checks the exact rows reached so far (turnNN.check); where one fails the driver exits 4, and
# where the record sync fails, 5; either way no further turn is to be sent.
# COMMUNITY names the community the run asks; GOAL the goal the user chooses there; MEMBER
# (default qa_member) the member whose record copy is synced and read, under RECORDS (default
# ~/.symposium/member). SYMPOSIUM is the command
# that runs Symposium (default: the installed skill's main.py).
set -eu
here=$(cd "$(dirname "$0")" && pwd)
qa=${QA:-$HOME/dev/qa-ask}
symposium=${SYMPOSIUM:-python3 $HOME/.claude/skills/symposium/scripts/main.py}
asks=${ASKS:-$HOME/.symposium-symposium}
run=$1; turn=$2; n=$(printf '%02d' "$turn"); prompt=$(cd "$(dirname "$3")" && pwd)/$(basename "$3")
dir=${RUNS:-$here/runs}/$run; mkdir -p "$dir"
mkdir -p "$qa"; cd "$qa"
if [ -f "$dir/session-id" ]; then
  if pgrep -f "claude -p .*$(cat "$dir/session-id")" >/dev/null; then
    echo "refusing: a turn of this session is still running" >&2; exit 3
  fi
  set -- --resume "$(cat "$dir/session-id")"
else
  rm -rf "$asks"
  # the marker says this folder holds only a rehearsal's files, so the next rehearsal may clean it
  mkdir -p "$asks" && : > "$asks/.rehearsal"
  rm -rf "$HOME/.claude/projects/$(printf '%s' "$qa" | tr '/' '-')/memory"
  uuidgen | tr 'A-Z' 'a-z' > "$dir/session-id"
  set -- --session-id "$(cat "$dir/session-id")"
fi
cp "$prompt" "$dir/turn$n.prompt.md"
model=${MODEL:-claude-sonnet-5-5}
claude -p "$@" --model "$model" --allowedTools Bash Read Write Edit Glob Grep WebSearch WebFetch Skill ToolSearch Agent --permission-mode acceptEdits --output-format stream-json --verbose < "$prompt" > "$dir/turn$n.jsonl" 2> "$dir/turn$n.stderr" || echo "exit $?" >> "$dir/turn$n.stderr"
python3 -I - "$dir/turn$n.jsonl" > "$dir/turn$n.reply.md" <<'PY'
import json,sys
res=None
for line in open(sys.argv[1],encoding='utf-8'):
    try: o=json.loads(line)
    except Exception: continue
    if o.get('type')=='result': res=o
if res: print(res.get('result') or '', '\n\n[turns:', res.get('num_turns'), 'duration_s:', round((res.get('duration_ms') or 0)/1000), 'cost_usd:', res.get('total_cost_usd'), 'error:', res.get('is_error'), ']')
else: print('[no result event]')
PY
# the run's folder, copied for the checks: the one ask run on the machine
rm -rf "$dir/rundir"; mkdir -p "$dir/rundir"
src=$(ls -d "$asks/runs/"*/ 2>/dev/null | head -1 || true)
[ -n "$src" ] && cp "$src"run.json "$src"goal_chooser.*.json "$dir/rundir/" 2>/dev/null || true
community=${COMMUNITY:?set COMMUNITY}
member=${MEMBER:-qa_member}
record="${RECORDS:-$HOME/.symposium/member}/$community/$member/record"
# shellcheck disable=SC2086
if ! $symposium sync --user-context "$community/$member" > "$dir/turn$n.sync" 2>&1; then
  echo "turn $n: the record sync failed — stop the run ($dir/turn$n.sync)"; exit 5
fi
events=""; for f in "$dir"/turn*.jsonl; do events="$events --events $f"; done
# shellcheck disable=SC2086
if python3 -I "$here/../check_ask.py" $events --run-dir "$dir/rundir" --record "$record" \
    --goal "${GOAL:?set GOAL}" --partial > "$dir/turn$n.check" 2>&1; then
  echo "turn $n: rows reached so far pass ($dir/turn$n.check)"
else
  echo "turn $n: a row failed — stop the run ($dir/turn$n.check)"; exit 4
fi
