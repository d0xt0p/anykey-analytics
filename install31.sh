#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
target=/apps/anykey-analytics
[[ -f "$target/.env" && -f "$target/report/dashboard.py" && "$PWD" != "$target" ]]
for test in check.py test_21.py test_22.py test_23.py test_rc2.py test_rc3.py test_rc31.py; do
    python3 "$test"
done
mkdir -p "$target/geo"
file="$target/geo/shlink-sources.txt"
if [[ ! -e "$file" ]]; then
    ( set -C; printf '%s\n' "${1:?Supply internal source IP observed in NPM}" > "$file" )
    if ! PYTHONPATH=report python3 -c 'from technical import gateways;from pathlib import Path;import sys;assert gateways(Path(sys.argv[1]))' "$file"; then
        rm -f "$file"
        exit 1
    fi
else
    grep -Fxq -- "${1:?Specify IP}" "$file" || { echo "Check $file · existing settings preserved";exit 1; }
fi
bash upgrade.sh "$target"
cd "$target"
bash verify23.sh
