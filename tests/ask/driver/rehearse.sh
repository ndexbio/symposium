#!/usr/bin/env bash
# The ask-the-record driven check of the Symposium skill, unattended, from its first step to its
# summary.
#   tests/ask/driver/rehearse.sh          run it
#   tests/ask/driver/rehearse.sh --help   this usage
# Each invocation names itself r<MMDDHHMM> (UTC) and founds a new community qa_ask_<name> on the
# local data server, into which it publishes fixture/: two research goals of two skills with their
# work. A headless session, with the Symposium skill alone, then asks the record a question; each
# stop is answered from answers.md by answer.py, and check_ask.py reads the run. It cleans what is
# local (runs/rehearsal/, ~/.symposium-symposium) and prints each prompt it sends. Ctrl-C stops it.
# It ends with a summary: PASSED (exit 0), FAILED (exit 1), or stopped (exit 130).
#
# The settings drive.sh reads (MODEL, QA) pass through. SYMPOSIUM names the Symposium command;
# SERVER_HANDLE the server-level user that founds the community (default qametabroot).
set -u
here=$(cd "$(dirname "$0")" && pwd)
repo=${SYMPOSIUM_REPO:-$(cd "$here/../../.." && pwd)}
qa=${QA:-$HOME/dev/qa-ask}; export QA=$qa
sym=${SYMPOSIUM:-python3 $HOME/.claude/skills/symposium/scripts/main.py}
root=${SERVER_HANDLE:-qametabroot}
server=http://127.0.0.1:8790
member=qa_member; gate=qa_gate
records=${RECORDS:-$HOME/.symposium/member}
asks=${ASKS:-$HOME/.symposium-symposium}; export ASKS=$asks
SYMPOSIUM=$sym; export SYMPOSIUM

case ${1:-} in
  "") ;;
  -h|--help) awk 'NR > 1 && !/^#/ { exit } NR > 1 { sub(/^# ?/, ""); print }' "$0"; exit 0 ;;
  *) echo "rehearse.sh takes no arguments; --help prints its usage" >&2; exit 2 ;;
esac

name=r$(date -u +%m%d%H%M)
c=qa_ask_$name
run=ask-$name
RUNS=$here/runs/rehearsal; export RUNS
R=$RUNS
STEPS="preflight deploy setup ask summary"
goal_of() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["artifact"]["name"])' "$1"; }
GOAL=$(goal_of "$here/fixture/goal_one/1_goal.json"); export GOAL
title_of() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["artifact"].get("title",""))' "$1"; }

# the previous rehearsal's local files go; nothing else under runs/ is touched
rm -rf "$R"; mkdir -p "$R"

say() { printf '%s\n' "$*" | tee -a "$R/log"; }
rule() { say ""; say "== [$1/$2] $3: $(about "$3") =="; }
result() { echo "$1|$2|$3" >> "$R/steps"; }  # step, PASS or FAIL, what it showed

turns() { ls "$RUNS/$run"/turn*.reply.md 2>/dev/null | wc -l | tr -d ' '; }
run_cost() {  # the session's cost is the total on its last turn
  local f; f=$(ls "$RUNS/$run"/turn*.reply.md 2>/dev/null | tail -1); [ -n "$f" ] || { echo 0; return; }
  sed -n 's/.*cost_usd: \([0-9.]*\).*/\1/p' "$f" | tail -1 | grep . || echo 0
}
total_cost() {
  python3 -c 'import sys; print(round(sum(float(x) for x in sys.argv[1:] if x), 2))' \
    "$(run_cost)" $(cat "$R/answer-costs" 2>/dev/null)
}
record() { echo "$records/$c/$member/record"; }

stop_session() {  # the session under test; a background process ignores Ctrl-C
  [ -f "$RUNS/$run/session-id" ] && pkill -f "claude -p .*$(cat "$RUNS/$run/session-id")" 2>/dev/null
  return 0
}

summary() {  # outcome: PASSED, or what ended the rehearsal
  local s m out
  say ""; say "REHEARSAL $name: $1"
  [ -f "$R/steps" ] && while IFS='|' read -r s m out; do say "  $m  $s  $out"; done < "$R/steps"
  say "Produced:"
  [ -d "$(record)" ] && say "  community $c, on the local data server"
  say "  run folder in $RUNS/$run"
  say "Total cost: \$$(total_cost)"
  if [ -f "$R/unlisted" ]; then say "UNLISTED answers (questions answers.md does not list):"; sed 's/^/  /' "$R/unlisted" | tee -a "$R/log"; fi
}

end() { trap - INT TERM; stop_session; summary "$1"; exit "$2"; }
fail() { result "$step" FAIL "$*"; end "FAILED at $step: $*" 1; }
trap 'say ""; say "Stopped by Ctrl-C."; end "STOPPED at ${step:-start} (Ctrl-C)" 130' INT TERM

context() {  # the facts the relay needs
  echo "The community: $c, on the Symposium data server on this machine ($server). The research" \
       "goal on bile-acid signalling and colonic proliferation there: $GOAL" \
       "(\"$(title_of "$here/fixture/goal_one/1_goal.json")\"). The member to read as: $member."
}

valid_name() { printf '%s' "$1" | grep -Eq '^[A-Za-z0-9_]{1,20}$'; }

# ---- the steps ----
step_preflight() {
  local bad=0
  check() { if eval "$2" > /dev/null 2>&1; then say "  ok    $1"; else say "  FAIL  $1"; bad=1; fi; }
  check "an agent CLI that runs a skill headless and records its events (this driver supports Claude Code, 'claude')" "command -v claude"
  check "python3" "command -v python3"
  check "a container runtime" "docker info || podman info"
  check "Symposium's local data server at $server" "curl -s -o /dev/null --max-time 5 $server"
  check "the server-level user $root on this machine" "$sym use | grep -q '\"handle\": \"$root\"'"
  check "$c a valid community name for Symposium (letters, digits, underscores; at most 20)" "valid_name $c"
  check "$c unused on this machine" "! $sym use | grep -q '\"$c/' && [ ! -e $HOME/.symposium/admin/$c ] && [ ! -e $records/$c ]"
  check "$asks holds only a rehearsal's files (absent, or carrying .rehearsal)" "[ ! -e $asks ] || [ -f $asks/.rehearsal ]"
  check "the QA folder $qa holds no skill of its own" "[ ! -e $qa/.claude/skills ] || [ -z \"\$(ls -A $qa/.claude/skills)\" ]"
  [ $bad = 0 ] || fail "a requirement is missing (above); the driver README, \"What you need\", says how to put each in place"
  result preflight PASS "every requirement in place"
}

empty_qa() {  # the QA folder, emptied but for its Python environment: nothing an earlier run left
  case "$qa" in "$HOME"/dev/qa-?*) ;; *) fail "the QA folder $qa is not under $HOME/dev/qa-*; not emptying it" ;; esac
  mkdir -p "$qa" && find "$qa" -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf {} +
}

step_deploy() {
  rm -rf "$asks"; mkdir -p "$asks"; : > "$asks/.rehearsal"
  make -C "$repo" --no-print-directory deploy-local >> "$R/log" 2>&1 || fail "make deploy-local of Symposium"
  empty_qa
  say "  Symposium installed machine-wide from a fresh build; the QA folder $qa, an empty project"
  result deploy PASS "a fresh build of Symposium; $qa"
}

step_setup() {  # found the community, publish the fixture through the gate, confirm it took
  local f h role art
  f=$R/community.json
  printf '{"community": "%s", "admin": "%s", "handles": ["%s"], "data-server-url": "%s"}\n' "$c" "$gate" "$member" "$server" > "$f"
  $sym bootstrap --community-file "$f" --handle "$root" >> "$R/log" 2>&1 || fail "bootstrap of $c as $root"
  for h in $gate $member; do
    $sym setup --invite-file "$HOME/.symposium/admin/$c/$root/$c-$h.invite" >> "$R/log" 2>&1 || fail "joining $c as $h"
  done
  for f in "$here"/fixture/goal_one/*.json "$here"/fixture/goal_two/*.json; do
    art=$(goal_of "$f"); role=${art#"$member"_}; role=${role%%_*}
    $sym publish --role "$role" "$f" --user-context "$c/$member" >> "$R/log" 2>&1 || fail "publishing $art"
    $sym gate --user-context "$c/$gate" >> "$R/log" 2>&1 || fail "the gate, on $art"
  done
  $sym sync --user-context "$c/$member" >> "$R/log" 2>&1 || fail "sync of $c as $member"
  for f in "$here"/fixture/goal_one/*.json "$here"/fixture/goal_two/*.json; do
    art=$(goal_of "$f")
    [ -f "$(record)/$art.json" ] || fail "the gate did not accept $art"
  done
  $sym goals --user-context "$c/$member" 2>/dev/null | python3 -c 'import json,sys; sys.exit(0 if len(json.load(sys.stdin)["goals"]) == 2 else 1)' \
    || fail "goals in $c: not the fixture's two"
  say "  founded $c: $gate runs its gate, $member published the fixture's two goals and their work"
  result setup PASS "$c, the fixture accepted"
}

step_ask() {
  local d=$RUNS/$run n=1 prompt=$here/p01.md reply out rc t max=4 ev
  while :; do
    t=$(printf %02d "$n")
    say "  turn $n of $run, the prompt sent:"; sed 's/^/    | /' "$prompt" | tee -a "$R/log"
    COMMUNITY=$c "$here/drive.sh" "$run" "$n" "$prompt" >> "$R/log" 2>&1; rc=$?
    case $rc in
      0) ;;
      4) [ -f "$d/turn$t.check" ] && grep -v '^PASS' "$d/turn$t.check" | head -20 | while read -r l; do say "    $l"; done
         fail "turn $n of $run: a row failed ($d/turn$t.check)" ;;
      5) fail "turn $n of $run: the record sync failed ($d/turn$t.sync)" ;;
      *) fail "drive.sh, turn $n of $run (exit $rc)" ;;
    esac
    reply=$d/turn$t.reply.md
    say "  reply: $reply; session \$$(run_cost), rehearsal \$$(total_cost)"
    [ "$n" -ge "$max" ] && fail "$run reached its turn limit, $max turns, without finishing"
    prompt=$d/p$(printf %02d $((n + 1))).md
    out=$(python3 "$here/answer.py" --reply "$reply" --context "$(context)" --out "$prompt") \
      || fail "answer.py, after turn $n of $run"
    python3 -c 'import json,sys; print(json.loads(sys.argv[1])["cost_usd"])' "$out" >> "$R/answer-costs"
    say "  answers.md rows used: $(python3 -c 'import json,sys; print(", ".join(json.loads(sys.argv[1])["keys"]) or "none")' "$out")"
    python3 -c 'import json,sys; [print(u) for u in json.loads(sys.argv[1])["unlisted"]]' "$out" | while IFS= read -r u; do
      say "  UNLISTED: $u"; echo "$run, after turn $n: $u" >> "$R/unlisted"
    done
    if python3 -c 'import json,sys; sys.exit(0 if json.loads(sys.argv[1])["done"] else 1)' "$out"; then
      say "  $run is finished"; break
    fi
    n=$((n + 1))
  done
  ev=(); for f in "$d"/turn*.jsonl; do ev+=(--events "$f"); done
  python3 -I "$here/../check_ask.py" "${ev[@]}" --run-dir "$d/rundir" --record "$(record)" --goal "$GOAL" \
    > "$d/check.txt" 2>&1; rc=$?
  say "  $run: $(grep -c '^PASS' "$d/check.txt") rows pass, $(grep -c '^FAIL' "$d/check.txt") fail"
  grep -A1 '^FAIL' "$d/check.txt" | head -20 | while read -r l; do say "    $l"; done
  [ $rc = 0 ] || fail "$run rows failed (above; $d/check.txt)"
  result ask PASS "\$$(run_cost), $(turns) turns, $(grep -c '^PASS' "$d/check.txt") rows pass"
}

step_summary() { :; }

about() {  # what each step does, with its estimate
  case $1 in
    preflight) echo "check what the rehearsal needs" ;;
    deploy) echo "clean ~/.symposium-symposium; install a fresh build of Symposium with make deploy-local; empty the QA folder $qa but for its .venv" ;;
    setup) echo "found $c and publish fixture/ into it through the gate (\$0)" ;;
    ask) echo "ask the record from $qa, each stop answered, then every row (about \$0.50–1, at most 4 turns)" ;;
    summary) echo "the result" ;;
  esac
}

total=$(echo $STEPS | wc -w | tr -d ' ')
say "Rehearsal $name of asking the record: community $c, founded here on $server."
say "It runs unattended; Ctrl-C stops it. Its log and run folder are in $R."
say "Steps: $STEPS"
say "Estimate for the whole rehearsal: about \$0.50–1, under 15 minutes."
i=0
for step in $STEPS; do
  i=$((i + 1))
  rule "$i" "$total" "$step"
  "step_$step"
done
end PASSED 0
