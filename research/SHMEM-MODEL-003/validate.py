#!/usr/bin/env python3
from evaluate import evaluate
# Previously recorded results from SHMEM-002, fixed snapshot f03a0f8.
# Order: default, buffers512, connections300, locks256, wal16mb,
# dsm32mb, io-sync, io-worker, logical0, prepared, mix.
cases=[('default',{}),('buffers512',dict(shared_buffers=65536)),('connections300',dict(max_connections=300)),('locks256',dict(max_locks_per_transaction=256)),('wal16mb',dict(wal_buffers=2048)),('dsm32mb',dict(min_dynamic_shared_memory=32)),('io-sync',dict(io_method=0)),('io-worker',dict(io_method=1,io_max_concurrency=32)),('logical0',dict(max_logical_replication_workers=0)),('prepared',dict(max_prepared_transactions=100)),('mix',dict(shared_buffers=65536,max_connections=300,max_locks_per_transaction=256,io_max_concurrency=32,min_dynamic_shared_memory=32))]
oracle={1:[156647424,571736064,173006848,163250176,172392448,190201856,156647424,153706496,156647424,162742272,635379712],16:[159793152,587481088,176152576,166395904,172392448,193347584,159793152,156852224,159793152,165888000,651124736]}
for w in (1,16):
    for (case,args),expected in zip(cases,oracle[w]):
        r=evaluate(wal_segment_size=w*1048576,**args)
        print(w,case,len(r['areas']),r['total'],expected,r['total']-expected)
        assert r['total']==expected,(w,case,r['total'],expected)
print('PASS 22/22 exact totals')
