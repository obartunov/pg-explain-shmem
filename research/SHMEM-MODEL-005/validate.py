import csv,random,subprocess
from pathlib import Path
from evaluate import evaluate
P=Path(__file__).resolve().parent
r=random.Random(20261205)
cases=[(b,0,128) for b in range(1,1025)]
cases += [(b,0,1) for b in [1,2,47,48,49,50,51,52,255,256,257,511,512,513,65535,65536,65537]]
cases += [(r.randint(1,10000),r.randint(0,1000),r.choice([1,10,64,128,256,1024])) for _ in range(1024)]
with (P/'validation.tsv').open('w') as f:
 w=csv.writer(f,delimiter='\t');w.writerow(['MaxBackends','max_prepared_xacts','max_locks_per_xact','name','model','oracle','alignment'])
 for args in cases:
  a=evaluate(*args);raw=subprocess.check_output([str(P/'native'),*map(str,args)],text=True)
  b=[(s,int(n),int(al)) for s,n,al in (line.split('\t') for line in raw.splitlines())]
  if a!=b:raise AssertionError((args,a,b))
  for name,n,al in a:w.writerow([*args,name,n,n,al])
print(f'PASS {len(cases)} configurations, {3*len(cases)} ordered request comparisons')
for args in [(0,0,1),(136,-1,128),(136,0,0),(262144,0,128)]:
 try:evaluate(*args)
 except ValueError:pass
 else:raise AssertionError(args)
print('PASS four out-of-domain controls')
for b in (255,256,257,258,511,512,513):
 a=evaluate(b,0,128);print('breakpoint',b,sum(v for _,v,_ in a),a[0][1],a[1][1])
