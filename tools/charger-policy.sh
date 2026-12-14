#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
#
# atom mainline MT6360 charger policy.
#
# This script only writes the documented power_supply sysfs attributes.
# It never touches charger registers directly.
#
# Order is important: V196B wrote AICR first and the following MIVR write
# caused AICR to fall back to 200 mA. V197 showed that writing
# ICHG/CV/IEOC first, then MIVR, and AICR last keeps AICR at 1.5 A.
#
# The values are the vendor atom values:
#   ICHG 2 A, CV 4.45 V, IEOC 200 mA, AICR 1.5 A.
#
# Run it from a systemd service or the initramfs after the MT6360 charger
# has probed. It re-applies the policy after a replug and repairs AICR if
# something else changes it.

set -u

PS_GLOB="/sys/class/power_supply/mt6360-chg*"
POLL_SECONDS=5
AICR_TARGET=1500000

log()
{
	echo "charger-policy: $*"
}

read_prop()
{
	cat "$1" 2>/dev/null || true
}

write_prop()
{
	path=$1
	value=$2

	if ! echo "$value" > "$path" 2>/dev/null; then
		log "write failed: ${path##*/}=$value"
		return 1
	fi
	return 0
}

find_power_supply()
{
	for path in $PS_GLOB; do
		if [ -d "$path" ]; then
			echo "$path"
			return 0
		fi
	done
	return 1
}

apply_policy()
{
	ps=$1

	# Keep this order. AICR must be last.
	write_prop "$ps/constant_charge_current" 2000000
	write_prop "$ps/constant_charge_voltage" 4450000
	write_prop "$ps/charge_term_current" 200000
	write_prop "$ps/input_current_limit" "$AICR_TARGET"

	log "applied online=$(read_prop "$ps/online")" \
	    "aicr=$(read_prop "$ps/input_current_limit")" \
	    "ichg=$(read_prop "$ps/constant_charge_current")" \
	    "cv=$(read_prop "$ps/constant_charge_voltage")" \
	    "ieoc=$(read_prop "$ps/charge_term_current")"
}

trap 'exit 0' INT TERM

last_online=

while :; do
	ps=$(find_power_supply) || {
		sleep 2
		continue
	}

	online=$(read_prop "$ps/online")
	if [ "$online" = "1" ]; then
		aicr=$(read_prop "$ps/input_current_limit")
		if [ "$online" != "$last_online" ] ||
		   [ "$aicr" != "$AICR_TARGET" ]; then
			apply_policy "$ps"
		fi
	fi

	last_online=$online
	sleep "$POLL_SECONDS"
done
