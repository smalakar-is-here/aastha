#!/bin/bash
# bash queue.sh jobs.txt     lines: <free MB needed> <name> <arguments of train_adapt.py>
# One job after the other. Before each job it waits until the shared GPU has had that much free memory for three checks in a row; other projects keep priority.
# A finished job (its .jsonl exists) is skipped, so the queue can be started again after an interruption. A job that fails (another project may take the memory first) is tried up to six times.
cd "$(dirname "$0")"; source ./env.sh
exec 9> $R/queue.lock; flock -n 9 || { echo "a queue is already running"; exit 1; }
while read -r need name args; do
  [ -z "$need" ] && continue
  for try in 1 2 3 4 5 6; do
    [ -s "$OUT/$name.jsonl" ] && break
    init=$(sed -n 's/.*--init \([^ ]*\).*/\1/p' <<< "$args")
    if [ -n "$init" ] && [ ! -s "$init/model.safetensors" ]; then echo "$(date -u +%FT%H:%M) SKIP $name: start weights are missing"; break; fi
    ok=0
    while [ $ok -lt 3 ]; do
      free=$(nvidia-smi | grep -oE '[0-9]+MiB / 32532MiB' | head -1 | awk -F'MiB' '{print 32532 - $1}')
      if [ "${free:-0}" -ge "$need" ]; then ok=$((ok + 1)); sleep 10; else ok=0; sleep 45; fi
    done
    echo "$(date -u +%FT%H:%M) start $name (free $free MB, try $try)"
    nice -n 5 $PY -u train_adapt.py $args --out "$OUT" > "$R/logs/$name.$try.log" 2>&1; code=$?
    echo "$(date -u +%FT%H:%M) end $name exit $code"
  done
done < "$1"
echo "$(date -u +%FT%H:%M) QUEUE FINISHED"
