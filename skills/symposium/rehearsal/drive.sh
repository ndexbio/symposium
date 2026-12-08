#!/bin/sh
# One turn of a rehearsal run's session, with the Symposium skill alone, in the QA folder. The
# session loads project settings and skills only (--setting-sources project): the rehearsal's own
# install in <QA>/.claude/skills, never the machine-wide skill, user settings or user CLAUDE.md.
# It runs at effort high.
#   drive.sh <part> <turn number> <prompt file>
# Everything kept (prompts, events, replies) goes to runs/<part>/, out of the session's sight.
# The first turn creates the session, after clearing Claude Code's project memory for the QA
# folder, so no earlier session's note carries over; later turns resume it. The session leads a
# process group of its own, and watch.py follows the turn: at a hard stop it writes
# turnNN.abort and stops the session, its group and anything running from the skill's run folder
# or the QA folder. After the turn the skill's run folders are copied to runs/<part>/rundir/.
# Settings: MODEL, QA, MAX_USD (this turn's spend limit, as the watcher estimates it),
# IDLE_MINUTES, COMMUNITY (the community this rehearsal founded) and GATE_PGID (the process group
# of the script's own gate, which the watcher's sweep leaves alone), set by rehearse.sh.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
qa=${QA:-$HOME/dev/qa-symposium}
skill_home=$HOME/.symposium-symposium
part=$1; n=$(printf '%02d' "$2"); prompt=$(cd "$(dirname "$3")" && pwd)/$(basename "$3")
dir=$here/runs/$part; mkdir -p "$dir"
cd "$qa"
if [ -f "$dir/session-id" ]; then
  if pgrep -f "claude -p .*$(cat "$dir/session-id")" >/dev/null; then
    echo "refusing: a turn of this session is still running" >&2; exit 3
  fi
  set -- --resume "$(cat "$dir/session-id")"
else
  rm -rf "$HOME/.claude/projects/$(printf '%s' "$qa" | tr '/.' '--')/memory"
  uuidgen | tr 'A-Z' 'a-z' > "$dir/session-id"
  set -- --session-id "$(cat "$dir/session-id")"
fi
cp "$prompt" "$dir/turn$n.prompt.md"
# BACKGROUND_WAIT_CEILING_MS (rehearse.sh): how long the turn waits for its background work after its
# reply, passed under the one name Claude Code reads it by
python3 -c 'import os,sys; os.setpgrp(); os.execvp(sys.argv[1], sys.argv[1:])' \
  claude -p "$@" --setting-sources project --effort high --model "${MODEL:-claude-sonnet-5-5}" \
  --allowedTools Bash Read Write Edit Glob Grep WebSearch WebFetch Skill ToolSearch Agent \
  --permission-mode acceptEdits --output-format stream-json --verbose \
  --settings "{\"env\":{\"CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS\":\"$BACKGROUND_WAIT_CEILING_MS\"}}" \
  < "$prompt" > "$dir/turn$n.jsonl" 2> "$dir/turn$n.stderr" &
cpid=$!  # also the session's process group
# passed in the environment, not on the command line, so the watcher never matches itself
SWEEP_MATCH="$skill_home,$qa" SWEEP_KEEP="${GATE_PGID:-}" python3 -I "$here/watch.py" \
  --events "$dir/turn$n.jsonl" --pid "$cpid" --pgid "$cpid" --community "${COMMUNITY:?set COMMUNITY}" \
  --max-usd "${MAX_USD:?set MAX_USD}" --idle-minutes "${IDLE_MINUTES:-30}" \
  --abort-file "$dir/turn$n.abort" > "$dir/turn$n.watch" 2>&1 &
wpid=$!
wait "$cpid" || echo "exit $?" >> "$dir/turn$n.stderr"
wait "$wpid" 2>/dev/null || true
for r in "$skill_home"/runs/*/; do
  [ -d "$r" ] || continue
  mkdir -p "$dir/rundir"
  for f in "$r"*.json; do if [ -f "$f" ]; then cp "$f" "$dir/rundir/"; fi; done
done
python3 -I - "$dir/turn$n.jsonl" > "$dir/turn$n.reply.md" <<'PY'
import json, sys
res = None
for line in open(sys.argv[1], encoding="utf-8"):
    try:
        o = json.loads(line)
    except ValueError:
        continue
    if o.get("type") == "result":
        res = o
print(res.get("result") or "" if res else "[no result event]")
PY
