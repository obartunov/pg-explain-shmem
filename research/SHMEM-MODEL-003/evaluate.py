#!/usr/bin/env python3
"""Exact size evaluator for the tested build; no PGDATA or postgres process."""
from pathlib import Path
import subprocess, json
# Values are internal GUC units on the fixed 8 KiB block, x86-64 build.
DEFAULTS=dict(shared_buffers=16384,max_connections=100,autovacuum_worker_slots=16,max_worker_processes=8,max_wal_senders=10,max_prepared_transactions=0,max_locks_per_transaction=128,wal_segment_size=16777216,wal_buffers=-1,max_pred_locks_per_transaction=64,hot_standby=1,min_dynamic_shared_memory=0,io_max_concurrency=-1,io_method=1,io_max_combine_limit=16,max_logical_replication_workers=4)
EXE=Path(__file__).resolve().parent/'model'
def evaluate(**changes):
    unknown=changes.keys()-DEFAULTS.keys()
    if unknown: raise ValueError(f'unknown inputs {unknown}')
    p=DEFAULTS|changes
    text=subprocess.check_output([str(EXE),*map(str,p.values())],text=True)
    rows=[line.split('\t') for line in text.splitlines()]
    assert rows[-1][0]=='TOTAL'
    return dict(total=int(rows[-1][1]),areas={name:int(size) for name,size,alignment in rows[:-1]},alignments={name:int(alignment) for name,size,alignment in rows[:-1]})
if __name__=='__main__':
    import sys
    print(json.dumps(evaluate(**{k:int(v) for k,v in (a.split('=',1) for a in sys.argv[1:])}),indent=2))
