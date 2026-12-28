#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
for test in check.py test_21.py test_22.py test_23.py test_rc2.py test_rc3.py test_rc31.py test_rc4.py; do
    python3 "$test"
done
if [[ ${1:-} == --test ]]; then exit 0; fi
target=${1:-/apps/anykey-analytics}
[[ -s "$target/geo/shlink-sources.txt" ]] || { echo "Check geo/shlink-sources.txt (see RC31.md)"; exit 1; }
bash upgrade.sh "$target"
cd "$target"
bash verify23.sh
