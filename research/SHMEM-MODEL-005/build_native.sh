#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
src=/tmp/pg-dev-kit/src
flags=(-D_GNU_SOURCE -I"$src/src/include" -I"$src/src/backend" -I/tmp/pg-dev-kit/install/include/postgresql/server -O2 -ffunction-sections -fdata-sections)
for n in native_lock native; do gcc "${flags[@]}" -c "$n.c" -o "$n.o"; done
gcc "${flags[@]}" -c "$src/src/backend/utils/hash/dynahash.c" -o hash_native.o
gcc "${flags[@]}" -c "$src/src/backend/utils/mmgr/mcxt.c" -o math_native.o
gcc -Wl,--gc-sections native_lock.o hash_native.o math_native.o native.o -o native
