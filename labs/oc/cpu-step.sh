#!/bin/bash
# One CPU overclock step: set the all-core turbo ratio, run stress-ng (with result checking) for N seconds,
# report max temperature, average clock, package power and errors. Needs root (sudo window).
# usage: sudo cpu-step.sh RATIO SECONDS
set -u
R=$1; T=${2:-180}
modprobe msr
H=$(printf '0x%02x%02x%02x%02x' $R $R $R $R)
wrmsr -a 0x1AD $H
[ "$(rdmsr -p0 0x1AD)" = "$(printf '%x' $((H)))" ] || { echo "ratio write did not stick: $(rdmsr -p0 0x1AD)"; exit 1; }
E0=$(cat /sys/class/powercap/intel-rapl:0/energy_uj); MCE0=$(journalctl -k -b | grep -ci "mce\|machine check\|hardware error")
stress-ng --matrix 8 --matrix-method prod --verify --timeout ${T}s --metrics-brief > /tmp/oc-stress.log 2>&1 &
SP=$!; maxt=0; sum=0; n=0
while kill -0 $SP 2>/dev/null; do
  t=$(($(cat /sys/class/hwmon/hwmon*/temp1_input 2>/dev/null | sort -n | tail -1)/1000))
  for f in /sys/class/hwmon/hwmon*/name; do [ "$(cat $f)" = coretemp ] && t=$(($(cat ${f%name}temp1_input)/1000)); done
  [ $t -gt $maxt ] && maxt=$t
  mhz=$(awk '/cpu MHz/{s+=$4;c++} END{printf "%d", s/c}' /proc/cpuinfo); sum=$((sum+mhz)); n=$((n+1))
  if [ $t -ge 92 ]; then kill $SP; echo "ABORT: ${t}C"; fi
  sleep 2
done
wait $SP; rc=$?
E1=$(cat /sys/class/powercap/intel-rapl:0/energy_uj); MCE1=$(journalctl -k -b | grep -ci "mce\|machine check\|hardware error")
echo "ratio $R: stress rc=$rc, max ${maxt}C, avg $((sum/n)) MHz, pkg $(( (E1-E0)/1000000/T )) W, new MCE lines $((MCE1-MCE0)), $(grep -o 'matrix.*' /tmp/oc-stress.log | tail -1)"
grep -iE "fail|error|verif" /tmp/oc-stress.log | head -3
