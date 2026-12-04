import sys,random,itertools,csv
from pathlib import Path
from evaluate_graph import evaluate
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'shmem-model-003'))
from evaluate import evaluate as native
areas=['AioBackend','AioHandle','AioHandleIOV','AioHandleData']
r=random.Random(20261205)
# 901 contiguous points, plus 300 multidimensional scenarios.
cases=[dict(max_connections=i) for i in range(100,1001)]
for i in range(300):
 cases.append(dict(shared_buffers=r.choice([128,256,1024,16384,65536,131072]),max_connections=r.randint(10,1000),autovacuum_worker_slots=r.choice([1,16,32]),max_worker_processes=r.choice([0,8,32]),max_wal_senders=r.choice([0,10,32]),wal_segment_size=r.choice([1<<20,16<<20,64<<20]),io_max_concurrency=r.choice([-1,1,8,32,64]),io_max_combine_limit=r.choice([1,4,16,32])))
# Earlier native model is an implementation oracle; historical rows and totals
# from real PostgreSQL are an independent oracle for their original cases.
rows=[]
for j,p in enumerate(cases):
 x=evaluate(**p);y=native(**p)['areas'];assert all(x[k]==y[k] for k in areas),(p,x,{k:y[k] for k in areas})
 # Auto WAL prediction must reproduce the native auto XLOG Ctl size when set explicitly.
 z=native(**p,wal_buffers=x['auto_wal_buffers'])['areas'];assert z['XLOG Ctl']==y['XLOG Ctl'],(p,x,y['XLOG Ctl'],z['XLOG Ctl'])
 rows.append((j,p.get('max_connections'),x['effective_io_max_concurrency'],sum(x[k] for k in areas),y['XLOG Ctl']))
 if j%300==0:print('checked',j+1,flush=True)
with Path(__file__).with_name('validation.tsv').open('w') as f:
 w=csv.writer(f,delimiter='\t');w.writerow(['case','connections','effective_concurrency','aio_variable_bytes','xlog_ctl']);w.writerows(rows)
print(f'PASS {len(cases)} scenarios, {len(cases)*len(areas)} AIO area comparisons and {len(cases)} auto WAL comparisons')
print('AIO subtotal downward steps:',sum(rows[i][3]<rows[i-1][3] for i in range(1,901)))
for p in [dict(shared_buffers=0),dict(io_max_concurrency=0),dict(wal_segment_size=3<<20),dict(max_connections=-1),dict(unknown=1)]:
 try:evaluate(**p)
 except ValueError:pass
 else:raise AssertionError(p)
print('PASS 5 invalid-input negative controls')
