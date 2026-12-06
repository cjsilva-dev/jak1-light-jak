#!/bin/bash
# Scans the ground of a list of Jak 1 levels for the flight streamer's ground map.
#
# usage: lj-mapscan.sh <game dir> <out file> level=continue [level=continue ...]
#   <game dir>   the built mod: <game dir>/data/goal_src/jak1 is its source tree, <game dir>/data/log its game logs
#   <out file>   the scan; MS/MR/MSEND lines are appended (levels already in it are skipped)
#   level=continue   a level name and a continue point inside it, e.g. village1=village1-hut beach=beach-start
#
# Before running it, on the same computer (Linux or macOS, with tmux):
#   1. start goalc in tmux:   tmux -L goal1 new-session -d -s goal "cd <game dir> && ./goalc --game jak1"
#      (plus the options your install needs, such as --iso-path)
#   2. start the game in debug mode (gk ... -debug, or the launcher's debug boot) and wait for the title screen
#   3. connect the REPL:      tmux -L goal1 send-keys -t goal "(lt)" Enter
# Environment: LJ_TMUX_SOCKET (default goal1), LJ_TMUX_SESSION (default goal).
#
# For each level it teleports to the continue, waits for the level to be active, scans it (lj-mapscan.gc, next to
# this script) and reads the result from the game log. Then: mapgen.py jak1 <out file> <repo>/goal_src/jak1.
[ $# -ge 3 ] || { sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
P=$1; out=$2; shift 2
sock=${LJ_TMUX_SOCKET:-goal1}; sess=${LJ_TMUX_SESSION:-goal}
here=$(cd "$(dirname "$0")" && pwd)
[ -d "$P/data/goal_src/jak1" ] || { echo "FAIL no $P/data/goal_src/jak1"; exit 1; }
tmux -L "$sock" has-session -t "$sess" 2>/dev/null || { echo "FAIL no goalc REPL in tmux (socket $sock, session $sess)"; exit 1; }
pgrep -x gk >/dev/null || { echo "FAIL the game (gk) is not running"; exit 1; }
# send one GOAL form to the REPL, then wait $2 seconds (default 2)
ask() { tmux -L "$sock" send-keys -t "$sess" "$1" Enter; sleep "${2:-2}"; }
log() { ls -t "$P"/data/log/jak1.*.log | head -1; }
cp "$here/lj-mapscan.gc" "$P/data/goal_src/jak1/"
ask '(ml "goal_src/jak1/lj-mapscan.gc")' 6
for arg in "$@"; do
  lv=${arg%%=*}; cn=${arg#*=}
  grep -qa "^MSEND $lv " "$out" 2>/dev/null && { echo "$lv: already scanned"; continue; }
  L=$(log); n=$(wc -l < "$L")
  ask "(ms-go-c \"$cn\")"; sleep 4
  if tail -n +$((n+1)) "$L" | grep -qa "^MG-FAIL"; then echo "$lv: no continue $cn"; continue; fi
  ok=0
  for i in $(seq 1 40); do
    sleep 1; m=$(wc -l < "$L"); ask "(ms-status (quote $lv))" 0.5
    tail -n +$((m+1)) "$L" | grep -qa "^MQ $lv active" && { ok=1; break; }
    pgrep -x gk >/dev/null || { echo "$lv: GAME DIED"; exit 1; }
  done
  [ $ok = 1 ] || { echo "$lv: never active"; continue; }
  sleep 4
  m=$(wc -l < "$L"); ask "(lj-mapscan (quote $lv))" 0.5
  for i in $(seq 1 240); do sleep 1; tail -n +$((m+1)) "$L" | grep -qa "^MSEND $lv\|^MS-FAIL $lv" && break; done
  tail -n +$((m+1)) "$L" | grep -a "^MS \|^MR \|^MSEND \|^MS-FAIL" >> "$out"; tail -n +$((m+1)) "$L" | grep -a "^MSB " | head -12
  echo "$lv: $(tail -n +$((m+1)) "$L" | grep -a '^MS \|^MSEND \|^MS-FAIL' | tr '\n' ' ')"
  pgrep -x gk >/dev/null || { echo "GAME DIED after $lv"; exit 1; }
done
rm -f "$P/data/goal_src/jak1/lj-mapscan.gc"
