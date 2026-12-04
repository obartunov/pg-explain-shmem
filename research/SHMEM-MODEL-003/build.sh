#!/usr/bin/env bash
# Fixed, configured f03a0f8 development kit. No postgres binary execution.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
kit=/tmp/pg-dev-kit
src=$kit/src
work=$(mktemp -d /tmp/shmem-model-build.XXXXXX)
cp "$here/generate.py" "$here/model.c" "$work/"
# generate the wait-event include needed by the original translation unit
(cd "$src/src/backend/utils"; perl activity/generate-wait_event_types.pl --code activity/wait_event_names.txt)
cp "$src/src/backend/utils/pgstat_wait_event.c" "$kit/install/include/postgresql/server/utils/"
python "$work/generate.py" > "$here/build.log" 2>&1
if grep -Eq ' [1-9][0-9]*$' "$here/build.log" && grep -E '^src_.* [1-9][0-9]*$' "$here/build.log"; then exit 1; fi
# Project pgstat's metadata table: its callbacks are outside the sizing slice.
python - "$src/src/backend/utils/activity/pgstat.c" "$work/pgstat-projection.c" <<'PY'
from pathlib import Path
import re,sys
s=Path(sys.argv[1]).read_text(); a=s.index('static const PgStat_KindInfo pgstat_kind_builtin_infos['); b=s.index('\n};',a)+3
q,n=re.subn(r'(\.\w+\s*=\s*)pgstat_\w+_cb(\s*,)',r'\1NULL\2',s[a:b]); assert n==43,n
Path(sys.argv[2]).write_text(s[:a]+q+s[b:])
PY
flags=(-D_GNU_SOURCE -I"$src/src/include" -I"$kit/install/include/postgresql/server" -I"$kit/install/include/postgresql/internal" -O2 -fPIC -flto -fvisibility=hidden -ffunction-sections -fdata-sections)
gcc "${flags[@]}" -c "$src/src/backend/utils/init/globals.c" -o "$work/globals.o"
gcc "${flags[@]}" -c "$src/src/backend/storage/buffer/bufmgr.c" -o "$work/bufmgr.o"
gcc "${flags[@]}" -c "$work/pgstat-projection.c" -o "$work/pgstat.o"
gcc "${flags[@]}" -c "$work/model.c" -o "$work/model.o"
gcc -flto -Wl,--gc-sections "$work"/*.o -L"$kit/install/lib" -lpgcommon -lpgport -o "$here/model" > "$here/link.log" 2>&1
cp "$work/roots.json" "$here/roots.json"
echo "Generated in $work" >&2
