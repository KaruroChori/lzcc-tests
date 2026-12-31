#!/usr/bin/env bash
# Prepare a Linux benchmark host for repeatable timing runs.
#
# Sets the CPU frequency governor to performance, sets energy_performance_preference
# to performance where available, and disables Intel Turbo Boost so runs do not
# drift with CPU frequency. Requires root privileges.
#
# The sudo password is read from $LZCC_BENCH_SUDO_FILE, default /tmp/svpw.
# On the xenos benchmark host the password is in /tmp/svpw. If the file does not
# exist, the script falls back to normal interactive sudo.
#
# Usage:
#   bench/tools/prepare-host.sh
#   LZCC_BENCH_SUDO_FILE=/path/to/password bench/tools/prepare-host.sh
set -euo pipefail

SUDO_FILE=${LZCC_BENCH_SUDO_FILE:-/tmp/svpw}
if [ -f "$SUDO_FILE" ]; then
    sudo_run() { sudo -S -p '' "$@" < "$SUDO_FILE"; }
    echo "prepare-host: using sudo password file $SUDO_FILE"
else
    sudo_run() { sudo "$@"; }
    echo "prepare-host: $SUDO_FILE not found; using interactive sudo"
fi

write_cpu_files() {
    local name=$1 value=$2
    sudo_run sh -c '
        set -e
        name=$1
        value=$2
        found=0
        for f in /sys/devices/system/cpu/cpu*/cpufreq/"$name" \
                 /sys/devices/system/cpu/cpu*/cpufreq/intel_pstate/"$name"; do
            [ -e "$f" ] || continue
            printf "%s\n" "$value" > "$f"
            found=1
        done
        exit 0
    ' sh "$name" "$value"
}

if compgen -G '/sys/devices/system/cpu/cpu*/cpufreq/scaling_governor' >/dev/null; then
    write_cpu_files scaling_governor performance
fi
if compgen -G '/sys/devices/system/cpu/cpu*/cpufreq/energy_performance_preference' >/dev/null; then
    write_cpu_files energy_performance_preference performance
fi
if [ -e /sys/devices/system/cpu/intel_pstate/no_turbo ]; then
    sudo_run sh -c 'printf "1\n" > /sys/devices/system/cpu/intel_pstate/no_turbo'
fi

echo "prepare-host: governor: $(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor 2>/dev/null | sort -u | tr '\n' ' ')"
if [ -e /sys/devices/system/cpu/intel_pstate/no_turbo ]; then
    echo "prepare-host: no_turbo: $(cat /sys/devices/system/cpu/intel_pstate/no_turbo)"
fi
if compgen -G '/sys/devices/system/cpu/cpu*/cpufreq/scaling_max_freq' >/dev/null; then
    echo "prepare-host: max_freq_khz: $(cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_max_freq | sort -u | tr '\n' ' ')"
fi
echo "prepare-host: ready (pin benchmark processes with bench/run.py --pin-cpus 0-15)"
