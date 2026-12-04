# SHMEM-002: cluster-independent core sizing

Feasibility experiment, not proposed production CLI. Tested Linux x86_64 Debian 13, GCC 14.2, debug/cassert, PostgreSQL 20devel snapshot f03a0f879631d2e310f01d9bf0016d5298f4dbe0. The core-only calculation is a sizing scenario using compiled defaults and explicit command-line overrides; it is not a prediction of an existing cluster's configuration or a startup validator.

Prerequisite: restored and checksum-verified pg-dev-kit-f03a0f8-full.tar.gz (SHA256 4b784e158eaced17683a6f4c294505b0d2d6cc6fafc7b93ccb3ed59d4e6705b9), at /tmp/pg-dev-kit. Follow the previous SHMEM-EXPLAIN-001 reproduction and developer kit instructions. Use only a dedicated disposable test instance, no production PGDATA, no network listeners. Owner oai, non-root database processes.

From a fresh kit, after stock smoke and stop, save the stock executable as install/bin/postgres.stock. Apply patches/0001-explain-shmem.patch followed by patches/0002-core-estimate-experiment.patch from the repository to the kit's src/ tree. The second is a delta against the first. Use git apply --check before each. Build the same configured backend as in SHMEM-EXPLAIN-001:

    cd /tmp/pg-dev-kit/src
    make -C src/backend -j4 generated-headers
    make -C src/port -j4 all
    make -C src/common -j4 all
    make -C src/backend -j4 postgres
    cp src/backend/postgres ../install/bin/postgres

Use the normal lab owner for compilation. Test script assumes /tmp/shmem-lab is a newly created, dedicated test location; do not use an existing cluster at that path. From a clean setup with free local socket port 55433, prepare the two test clusters (root for ownership only):

    install -d -m 0700 -o oai -g oai /tmp/shmem-lab/empty /tmp/shmem-lab/clusters /tmp/shmem-lab/sock
    for n in 1 16; do
      runuser -u oai -- env -u PGDATA /tmp/pg-dev-kit/install/bin/initdb -D /tmp/shmem-lab/clusters/wal$n --wal-segsize=$n --no-sync --locale=C -A trust
    done

Then execute python research/SHMEM-002/test.py. It deliberately replaces config files in these newly initialized lab clusters with empty configurations and passes all relevant scenario settings on the command line. It checks contribution sums, exact ordered row equality, stock -C results, independent actual segment totals in six cases, live PID preservation, SQL liveness and six rejection cases. It also preserves the expected negative example (min_wal_size=2MB accepted by core sizing but invalid for a 16MiB WAL segment). See matrix.log. Each command's stdout/stderr/return code is captured in runtime/. The original run was completed after fixing an invalid log-file path and correcting the negative example from 1MB (already rejected by the GUC range) to 2MB.

Optional Frida: restore the saved Frida 17.28.0 wheel, verify its hash, install locally in the lab owner's Python environment, perform the owner-matched attach/call-count/detach/SQL smoke test, then run trace.py core and trace.py full as that owner with the clusters stopped. No security configuration changes. See trace-summary.log. The original trace compared a 1MiB WAL-segment scenario at shared_buffers=512MB. 24 symbols resolved; XLOGChooseNumBuffers was unavailable as a named hook; 76 names and one request pass in each path. The trace is selected instrumentation, not a complete filesystem syscall audit.

Demonstration (run from empty directory as normal non-root user):

    env -u PGDATA /tmp/pg-dev-kit/install/bin/postgres --explain-shmem=core -c shared_buffers=64GB -c max_connections=1000

Observed total 70460448768 bytes and 33599 huge pages at 2097152 bytes each. Not an allocation test.

Core mode deliberately does not read configuration files or load nonempty shared_preload_libraries; it rejects -D, explicit nonempty data_directory, config_file and -C. PGDATA environment is ignored. An optional --estimate-wal-segment-size=1MB uses the existing internal GUC and its check hook. Default 16MiB on this build. Full mode remains the prior offline exact path and uses the existing interlock. Two full-mode compatibility cases were rerun (pg_stat_statements and mixed legacy/new requests); exact totals and actual named allocations unchanged. This prototype is not a complete policy for arbitrary GUC options; no new extension ABI or startup-validation guarantees.

Key published source/log blobs were verified after upload against the local Git object hashes:
- second patch: b2682d3b57840a773f8b9723f1868d136c9589ce
- test.py: 2ffe0a9db7c64d032718ef75a9cd8471e0ed48b2
- trace.py: d38b3ab6605dbb9698e5f486da33484451119203
- matrix.log: 9de936af657b9cfa1d19dfe8e56526c0b9054bfc
- trace-summary.log: 33fc7e26be19f3f802acd93c07c5b38563aa71ee

Full per-command logs and full dynamic traces remain in the separate local evidence bundle, not all published in this repository.
