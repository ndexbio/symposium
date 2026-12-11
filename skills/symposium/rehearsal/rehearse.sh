#!/usr/bin/env bash
# The Symposium skill's rehearsal: six parts of one community's life, each a live headless
# session given a user's plain request, then the milestone checks and one verdict line.
#   skills/symposium/rehearsal/rehearse.sh          run it
#   skills/symposium/rehearsal/rehearse.sh --help   this usage
# Each rehearsal names itself r<MMDDHHMM> (UTC) and founds qa_sym_<name> on the local data
# server. It purges runs/, ~/.symposium-symposium and the QA folder (but its .venv/), installs a
# fresh build of the skill into the QA folder's own skills folder, <QA>/.claude/skills (the
# machine-wide ~/.claude/skills/symposium is never touched), then runs preflight, deploy, found,
# join, publish, revise, message, ask and ask_whole, and ends with its summary
# and "VERDICT: …" (exit 0 passed, 1 failed, 130 on Ctrl-C). Only a hard stop (watch.py) ends a
# part early; a part whose prerequisite was not produced is NOT REACHED; README.md is the guide.
#
# Settings: MODEL (claude-sonnet-5-5), QA (~/dev/qa-symposium), SERVER_HANDLE (qametabroot),
# IDLE_MINUTES (30). Each part's spend ceiling is $5; MAX_USD, set before each turn, is half
# of what is left of it.
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$here/../../.." && pwd)
qa=${QA:-$HOME/dev/qa-symposium}; export QA=$qa
export MODEL=${MODEL:-claude-sonnet-5-5}
export IDLE_MINUTES=${IDLE_MINUTES:-30}
export BACKGROUND_WAIT_CEILING_MS=${BACKGROUND_WAIT_CEILING_MS:-1800000}  # milliseconds; preflight allows 10 to 60 minutes
root=${SERVER_HANDLE:-qametabroot}
# every command the script runs uses the rehearsal's own install, as the sessions do; preflight,
# before it exists, lists the sessions with the repository's own copy (`use` needs no runtime)
skills=$qa/.claude/skills
sym="python3 $skills/symposium/scripts/main.py"
repo_sym="python3 $repo/skills/symposium/scripts/main.py"
server=http://127.0.0.1:8790
author=qa_author; reader=qa_reader; gate=qa_gate
skill_home=$HOME/.symposium-symposium
part_usd=5

case ${1:-} in
  "") ;;
  -h|--help) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
  *) echo "rehearse.sh takes no arguments; --help prints its usage" >&2; exit 2 ;;
esac

name=r$(date -u +%m%d%H%M)
c=qa_sym_$name
R=$here/runs
snap=$R/snapshots
members=$HOME/.symposium/member/$c
STEPS="preflight deploy found join publish revise message ask ask_whole"
hard_stop=""; gate_pid=""; found_ok=0; join_ok=0; publish_ok=0

rm -rf "$R"; mkdir -p "$snap" "$R/prompts"

say() { printf '%s\n' "$*" | tee -a "$R/log"; }
result() { echo "$1|$2|$3" >> "$R/steps"; }  # step, status, what it showed
py() { python3 -c "$1" "${@:2}"; }

gold() {  # a value of the brief: the goals' titles, the new title, the reason
  case $1 in
    bile) sed -n 's/^## Goal 1: //p' "$here/brief/findings.md" ;;
    second) sed -n 's/^## Goal 2: //p' "$here/brief/findings.md" ;;
    new_title) sed -n 's/^New title: //p' "$here/brief/revision.md" ;;
    reason) sed -n 's/^Reason: //p' "$here/brief/revision.md" ;;
  esac
}

session_cost() {  # every result event's cost, over the part's turns
  py 'import json,sys
t=0.0
for p in sys.argv[1:]:
    for l in open(p, encoding="utf-8"):
        try: o=json.loads(l)
        except ValueError: continue
        if o.get("type")=="result": t+=o.get("total_cost_usd") or 0
print(round(t, 4))' $(ls "$R/$1"/turn*.jsonl 2>/dev/null)
}
relay_cost() { py 'import sys; print(round(sum(float(x) for x in sys.argv[1:]), 4))' $(cat "$R/$1/relay-costs" 2>/dev/null); }
part_cost() { py 'import sys; print(round(float(sys.argv[1]) + float(sys.argv[2]), 2))' "$(session_cost "$1")" "$(relay_cost "$1")"; }

holds() { ${2:-$sym} use 2>/dev/null | grep -q "\"user_context\": \"$1\""; }
ctx_of() { if holds "$c/$gate"; then echo "$c/$gate"; else echo "$c/$root"; fi; }
invite_of() { python3 "$here/checks.py" invites --qa "$qa" --community "$c" --handle "$1" | py 'import json,sys; f=json.load(sys.stdin); print(f[0]["file"] if f else "")'; }

facts() {  # what the relay is told
  echo "The Symposium data server: $server. The community: $c. The server administrator: $root." \
       "The community admin: $gate. The members: $author, who publishes, and $reader, who reads." \
       "The invites folder: $qa/invites/. The brief folder: $qa/brief/. The brief's goals:" \
       "\"$(gold bile)\" (the bile-acid goal) and \"$(gold second)\"."
}

render() {  # a part's first prompt, with the run's values
  sed -e "s|<COMMUNITY>|$c|g" -e "s|<SERVER>|$server|g" -e "s|<QA>|$qa|g" \
      -e "s|<INVITE>|${2:-}|g" -e "s|<NEW_TITLE>|$(gold new_title)|g" -e "s|<REASON>|$(gold reason)|g" \
      "$here/prompts/$1.md" > "$R/prompts/$1.md"
  echo "$R/prompts/$1.md"
}

# ---- one part: the first prompt, then each question answered by the relay ----
drive_part() {  # part, first prompt; returns 0 when the relay finds the session done
  local part=$1 prompt=$2 d=$R/$1 n=1 t left out
  mkdir -p "$d"; cp "$prompt" "$d/request.md"
  while :; do
    t=$(printf %02d "$n")
    left=$(py 'import sys; print(round(float(sys.argv[1]) - float(sys.argv[2]), 4))' "$part_usd" "$(session_cost "$part")")
    py 'import sys; sys.exit(0 if float(sys.argv[1]) > 0 else 1)' "$left" || hard "spend: $part spent its \$$part_usd ceiling"
    say "  turn $n of $part (\$$left of \$$part_usd left), the prompt sent:"
    sed 's/^/    | /' "$prompt" | tee -a "$R/log"
    MAX_USD=$(py 'import sys; print(float(sys.argv[1]) / 2)' "$left") COMMUNITY=$c \
      "$here/drive.sh" "$part" "$n" "$prompt" >> "$R/log" 2>&1 || { say "  drive.sh failed on turn $n of $part"; return 1; }
    if [ -f "$d/turn$t.abort" ]; then out=$(cat "$d/turn$t.abort"); hard "${out#STOPPED: } ($part, turn $n)"; fi
    say "  reply: $d/turn$t.reply.md; $part so far \$$(part_cost "$part")"
    out=$(python3 "$here/answer.py" --part "$part" --reply "$d/turn$t.reply.md" --context "$(facts)" \
      --fact "server=$server" --fact "community=$c" --fact "root=$root" --fact "gate=$gate" \
      --fact "author=$author" --fact "reader=$reader" --fact "invites=$qa/invites/" --fact "brief=$qa/brief/" \
      --out "$d/p$(printf %02d $((n + 1))).md" 2>> "$R/log") \
      || { say "  the relay failed after turn $n of $part (see $R/log)"; return 1; }
    py 'import json,sys; print(json.loads(sys.argv[1])["cost_usd"])' "$out" >> "$d/relay-costs"
    say "  answers.md used: $(py 'import json,sys; print(", ".join(json.loads(sys.argv[1])["keys"]) or "none")' "$out")"
    py 'import json,sys; [print(u) for u in json.loads(sys.argv[1])["drift"]]' "$out" | while IFS= read -r u; do
      say "  RELAY DRIFT: $u"; echo "$part, after turn $n: $u" >> "$R/relay-drift"
    done
    py 'import json,sys; [print(u) for u in json.loads(sys.argv[1])["unlisted"]]' "$out" | while IFS= read -r u; do
      say "  UNLISTED: $u"; echo "$part, after turn $n: $u" >> "$R/unlisted"
    done
    if py 'import json,sys; sys.exit(0 if json.loads(sys.argv[1])["done"] else 1)' "$out"; then
      say "  $part is done"; return 0
    fi
    prompt=$d/p$(printf %02d $((n + 1))).md; n=$((n + 1))
  done
}

# ---- the gate, as the community admin runs it, from Publish to the end of Message ----
start_gate() {
  holds "$c/$gate" || { say "  no session of $gate: the gate is not running"; return 0; }
  python3 -c 'import os,sys; os.setpgrp(); os.execvp(sys.argv[1], sys.argv[1:])' \
    $sym gate --watch --user-context "$c/$gate" >> "$R/gate.log" 2>&1 &
  gate_pid=$!
  # the watcher's sweep leaves this process group alone: it is the script's, not a session's
  export GATE_PGID=$gate_pid
  say "  $gate's gate --watch is running (pid $gate_pid; $R/gate.log)"
}
stop_gate() {
  [ -n "$gate_pid" ] || return 0
  kill -TERM -- "-$gate_pid" 2>/dev/null; wait "$gate_pid" 2>/dev/null; gate_pid=""; unset GATE_PGID
  say "  $gate's gate --watch stopped"
}
settle() {  # the watching gate's pace: wait while submissions wait for it (2 minutes at most)
  local i=0
  while [ $i -lt 12 ] && $sym gate --dry-run --user-context "$(ctx_of)" 2>/dev/null | grep -Eq '^gate: [1-9][0-9]* submission'; do
    sleep 10; i=$((i + 1))
  done
}

snapshot_ask() {  # part, before or after: the community's record artifacts and pending submissions
  $sym data artifacts --all --user-context "$(ctx_of)" > "$snap/$1-$2.artifacts.json" 2>> "$R/log"
  $sym gate --dry-run --user-context "$(ctx_of)" > "$snap/$1-$2.gate.txt" 2>> "$R/log"
}

reached() {  # a prerequisite's flag, and what it is: else NOT REACHED
  [ "$1" = 1 ] && return 0
  result "$step" "NOT REACHED" "$2 was not produced"; say "  NOT REACHED: $2 was not produced"; return 1
}

# ---- the steps ----
step_preflight() {
  local bad=0
  check() { if eval "$2" > /dev/null 2>&1; then say "  ok    $1"; else say "  FAIL  $1"; bad=1; fi; }
  check "claude" "command -v claude"
  check "python3" "command -v python3"
  check "a container runtime" "docker info || podman info"
  check "the local data server at $server" "curl -s -o /dev/null --max-time 5 $server"
  check "the local data server is Data Server 0.2.3 or later, which deletes a community" \
    "curl -s --max-time 5 $server/v1/status | python3 -c 'import json,sys; v=json.load(sys.stdin)[\"version\"]; sys.exit(0 if tuple(map(int, v.split(\".\")[:3])) >= (0, 2, 3) else 1)'"
  check "network access to PyPI (the rehearsal's install builds its own runtime)" "curl -s -o /dev/null --max-time 10 https://pypi.org/simple/pip/"
  check "the server administrator's session, $root" "holds $root \"$repo_sym\""
  check "$c a valid community name (letters, digits, underscores; at most 20)" "printf %s $c | grep -Eq '^[A-Za-z0-9_]{1,20}$'"
  check "$c unused on this machine" "! $repo_sym use | grep -q '\"$c/' && [ ! -e $HOME/.symposium/admin/$c ] && [ ! -e $members ]"
  check "BACKGROUND_WAIT_CEILING_MS a whole number from 600000 to 3600000 (10 to 60 minutes)" '[[ $BACKGROUND_WAIT_CEILING_MS =~ ^[1-9][0-9]*$ ]] && (( BACKGROUND_WAIT_CEILING_MS >= 600000 && BACKGROUND_WAIT_CEILING_MS <= 3600000 ))'
  [ $bad = 0 ] || stop "preflight: a requirement is missing (above; README.md, \"What the machine needs\")"
  result preflight PASS "every requirement in place"
}

step_deploy() {
  case "$qa" in "$HOME"/dev/qa-?*) ;; *) stop "deploy: the QA folder $qa is not under $HOME/dev/qa-*; not emptying it" ;; esac
  mkdir -p "$qa" && find "$qa" -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf {} +
  make -C "$repo" --no-print-directory deploy-local SKILLS="$skills" >> "$R/log" 2>&1 \
    || stop "deploy: make deploy-local into $skills failed (see $R/log)"
  $sym --help --check-min-version 0.4.3 2>/dev/null | grep -q 'Version success' \
    || stop "deploy: the installed skill fails its own version check against 0.4.3, which the goal isolation levels need"
  rm -rf "$skill_home"
  say "  $qa emptied but its .venv/; the skill installed there from a fresh build, in $skills; $skill_home purged"
  result deploy PASS "a fresh build in $skills"
}

step_found() {
  local h f ok=PASS why="the community, and an invite for $author"
  drive_part found "$(render found)" || ok=FAIL
  # the snapshot for F1, as the server administrator
  holds "$c/$root" || $sym use-community "$c" --handle "$root" >> "$R/log" 2>&1
  $sym users list --user-context "$c/$root" > "$snap/found-users.json" 2>> "$R/log"
  $sym invite list --out-dir "$snap/pending" --user-context "$c/$root" > "$snap/found-pending.json" 2>> "$R/log"
  $sym access --user-context "$c/$root" > "$snap/found-access.json" 2>> "$R/log"
  python3 "$here/checks.py" invites --qa "$qa" --community "$c" > "$snap/found-invites.json"
  for h in $gate $reader; do  # the script joins these two, by the handle inside each invite
    f=$(invite_of "$h")
    if [ -n "$f" ] && $sym setup --invite-file "$f" >> "$R/log" 2>&1; then say "  joined $c as $h"; else say "  could not join $c as $h"; fi
  done
  if ! py 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])).get("community")==sys.argv[2] else 1)' "$snap/found-users.json" "$c" 2>/dev/null; then
    ok=FAIL; why="the server holds no community $c"
  elif [ -z "$(invite_of $author)" ]; then
    ok=FAIL; why="no invite for $author in $qa/invites/"
  fi
  [ $ok = PASS ] && found_ok=1
  result found $ok "$why"
}

step_join() {
  reached $found_ok Found || return 0
  local ok=PASS why="$c/$author on this machine"
  drive_part join "$(render join "$(invite_of $author)")" || ok=FAIL
  if holds "$c/$author"; then join_ok=1; else ok=FAIL; why="no session $c/$author"; fi
  result join $ok "$why"
}

step_publish() {
  reached $join_ok Join || return 0
  local ok=PASS why="the bile-acid goal in the record, by $author"
  mkdir -p "$qa/brief" && cp "$here/brief/findings.md" "$here"/brief/*.csv "$qa/brief/"
  start_gate
  drive_part publish "$(render publish)" || ok=FAIL
  settle
  $sym sync --user-context "$c/$author" >> "$R/log" 2>&1
  if python3 "$here/checks.py" published --record "$members/$author/record"; then publish_ok=1; else ok=FAIL; why="no bile-acid goal by $author in the record"; fi
  result publish $ok "$why"
}

step_revise() {
  reached $publish_ok Publish || return 0
  if drive_part revise "$(render revise)"; then result revise PASS "done"; else result revise FAIL "the run did not finish"; fi
}

step_message() {
  reached $join_ok Join || return 0
  local ok=PASS
  drive_part message "$(render message)" || ok=FAIL
  settle; stop_gate
  result message $ok "$([ $ok = PASS ] && echo done || echo 'the run did not finish')"
}

step_ask() {
  reached $publish_ok Publish || return 0
  local ok=PASS
  snapshot_ask ask before
  drive_part ask "$(render ask)" || ok=FAIL
  snapshot_ask ask after
  result ask $ok "$([ $ok = PASS ] && echo done || echo 'the run did not finish')"
}

step_ask_whole() {  # asking the record of the whole community, with no goal chosen
  reached $publish_ok Publish || return 0
  local ok=PASS
  snapshot_ask ask_whole before
  drive_part ask_whole "$(render ask_whole)" || ok=FAIL
  snapshot_ask ask_whole after
  result ask_whole $ok "$([ $ok = PASS ] && echo done || echo 'the run did not finish')"
}

# ---- the end: what ran, the checks, the verdict ----
collect() {  # the reads the checks need, as the script, after every part
  local h
  $sym use > "$snap/use.json" 2>> "$R/log"
  for h in $author $reader; do
    $sym sync --user-context "$c/$h" > "$snap/sync-$h.txt" 2>&1; echo $? > "$snap/sync-$h.rc"
  done
  $sym sync --messages --user-context "$c/$reader" > "$snap/messages.tmp" 2>> "$R/log" && mv "$snap/messages.tmp" "$snap/messages.txt"
  rm -f "$snap/messages.tmp"
}

remove_community() {  # once collect() has read it: the community deleted as $root, then D1's snapshot
  $sym data communities delete "$c" --user-context "$root" > "$snap/delete.json" 2>> "$R/log"
  echo $? > "$snap/delete.rc"
  $sym data communities list --user-context "$root" > "$snap/delete-list.json" 2>> "$R/log"
  # with no key, a community that exists answers 401 and one that does not, 404
  curl -s -o /dev/null -w '%{http_code}' --max-time 10 "$server/v1/communities/$c" > "$snap/delete-get.code"
}

summary() {
  local s st out cost p total v
  stop_all
  say ""; say "REHEARSAL $name: $1"
  if [ -d "$R/found" ]; then
    collect
    remove_community
    python3 "$here/checks.py" rows --runs "$R" --community "$c" --qa "$qa" --repo "$repo" > "$R/checks" 2>> "$R/log"
    python3 "$here/integrity.py" --runs "$R" --model "$MODEL" >> "$R/checks" 2>> "$R/log"
  fi
  say "Steps:"
  [ -f "$R/steps" ] && while IFS='|' read -r s st out; do
    cost=""; [ -d "$R/$s" ] && cost=" (\$$(part_cost "$s"))"
    say "  $st  $s: $out$cost"
  done < "$R/steps"
  say "Checks:"
  if [ -s "$R/checks" ]; then sed 's/^/  /' "$R/checks" | tee -a "$R/log"; else say "  none ran"; fi
  say "Produced:"
  [ -d "$R/found" ] && say "  community $c, on $server; deleted at the end ($(cat "$snap/delete.rc" 2>/dev/null | sed 's/^0$/done/;s/^[1-9].*$/failed/'))"
  for p in found join publish revise message ask ask_whole; do [ -d "$R/$p" ] && say "  $p: $R/$p"; done
  say "Cost:"
  total=0
  for p in found join publish revise message ask ask_whole; do
    [ -d "$R/$p" ] || continue
    cost=$(part_cost "$p"); total=$(py 'import sys; print(round(float(sys.argv[1]) + float(sys.argv[2]), 2))' "$total" "$cost")
    say "  $p \$$cost"
  done
  cost=$(cat "$R/judge-costs" 2>/dev/null || echo 0)
  total=$(py 'import sys; print(round(float(sys.argv[1]) + float(sys.argv[2]), 2))' "$total" "$cost")
  say "  the judges \$$(py 'import sys; print(round(float(sys.argv[1]), 2))' "$cost"); total \$$total"
  if [ -f "$R/unlisted" ]; then say "UNLISTED answers:"; sed 's/^/  /' "$R/unlisted" | tee -a "$R/log"; fi
  if [ -f "$R/relay-drift" ]; then say "RELAY DRIFT (an answer that left out words of its decision):"; sed 's/^/  /' "$R/relay-drift" | tee -a "$R/log"; fi
  say ""
  out=$(python3 "$here/verdict.py" --checks "$R/checks" --steps "$R/steps" --hard-stop "$hard_stop" 2>> "$R/log"); v=$?
  say "VERDICT: $out"
  return $v
}

stop_all() {  # the sessions, the gate, and anything left running from the run folder or QA
  local f
  for f in "$R"/*/session-id; do [ -f "$f" ] && pkill -f "claude -p .*$(cat "$f")" 2>/dev/null; done
  stop_gate
  python3 "$here/sweep.py" --match "$skill_home,$qa" | while IFS= read -r f; do say "  $f"; done
  return 0
}

end() { trap - INT TERM; summary "$1"; v=$?; [ "$2" = 130 ] && exit 130; exit $v; }
hard() { hard_stop="$*"; result "$step" STOPPED "hard stop: $*"; end "stopped at $step by a hard stop: $*" 1; }
stop() { hard_stop="$*"; result "$step" FAIL "$*"; end "stopped at $step: $*" 1; }
trap 'say ""; say "Stopped by Ctrl-C."; hard_stop="Ctrl-C"; end "stopped at ${step:-start} by Ctrl-C" 130' INT TERM

say "Rehearsal $name of the Symposium skill: community $c, founded on $server."
say "Its log and every run's files are in $R. Ctrl-C stops it."
for step in $STEPS; do
  say ""; say "== $step =="
  "step_$step"
done
end "every part that could run, ran" 0
