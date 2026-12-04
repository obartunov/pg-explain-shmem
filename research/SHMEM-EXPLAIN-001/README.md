# SHMEM-EXPLAIN-001 reproduction

Prerequisite: the existing pg-dev-kit-f03a0f8-full.tar.gz, SHA256 `4b784e158eaced17683a6f4c294505b0d2d6cc6fafc7b93ccb3ed59d4e6705b9`. Linux x86_64 Debian 13, GCC 14.2, configured debug/cassert build. Do not apply to a production cluster. Restore into an empty `/tmp/pg-dev-kit` according to POSTGRES-DEV-HANDOFF-v2. Use the normal non-root lab owner. Default owner oai; tests use isolated Unix socket port 55432 and no TCP.

From the restored kit, with the server stopped, as the build owner (use root only for restoration/owner setup when needed):

```sh
cd /tmp/pg-dev-kit
./restore.sh
cp install/bin/postgres install/bin/postgres.stock
cd src
git apply --check /absolute/path/to/0001-explain-shmem.patch
git apply /absolute/path/to/0001-explain-shmem.patch
make -C src/backend -j4 generated-headers
make -C src/port -j4 all
make -C src/common -j4 all
make -C src/backend -j4 postgres
cp src/backend/postgres ../install/bin/postgres
cd ..
./runtime.sh start
./runtime.sh psql -v ON_ERROR_STOP=1 -f smoke.sql
./runtime.sh stop
```

Build test-only extension against unchanged public headers (as lab owner):

```sh
cd /absolute/path/to/shmem-explain-001
gcc -shared -fPIC -I/tmp/pg-dev-kit/install/include/postgresql/server \
  -I/tmp/pg-dev-kit/install/include/postgresql/internal probe.c \
  -o /tmp/pg-dev-kit/install/lib/postgresql/shmem_explain_probe.so
python test.py matrix 0 9
python test.py special
python test.py concurrency
```

`test.py` requires the existing private, stopped lab PGDATA and a writable logs directory. It intentionally checks a stale PID after SIGKILL of its own verified test process only. Do not use on any other data directory. `PG_BUILD_USER` selects the lab owner; tests run under that user or use runuser when invoked as root. The script captures per-command stdout/stderr/return codes; reruns overwrite same-named logs, so preserve original archive separately. `test.py matrix` compares exact actual size for unmodified and modified server under huge_pages=off, and rounded GUC values, checks report sum and names, and compares the file list/content before and after report in tested setups. `special` tests estimates with huge_pages=try/on and explicit huge_page_size=1GB, not actual huge page allocation. 

Optional dynamic trace: install the saved Frida wheel locally following POSTGRES-DEV-HANDOFF-v2/R3a, no security changes. Start the lab, execute `frida-smoke.py` under the server owner, stop the lab. Then run `trace-startup.py` under the same owner with Frida available, against the stopped lab. See raw logs. The probe logs each request and init callback; independent runtime oracle is the real server's `sum(allocated_size)` over `pg_shmem_allocations` including unused memory.

Sample: `/tmp/pg-dev-kit/install/bin/postgres -D /tmp/pg-dev-kit/state/data --explain-shmem` while stopped. This command takes the usual temporary PGDATA lock; `pg_ctl status` may report running during calculation. A running actual server is deliberately not supported.
