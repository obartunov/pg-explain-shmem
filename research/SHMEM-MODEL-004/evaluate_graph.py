"""Pure Python evaluator. No native code, subprocess, LLVM, PGDATA or postgres."""
import json,operator as o
from pathlib import Path
G=json.loads(Path(__file__).with_name('graph.json').read_text())
DEFAULTS=dict(shared_buffers=16384,max_connections=100,autovacuum_worker_slots=16,max_worker_processes=8,max_wal_senders=10,wal_segment_size=16777216,io_max_concurrency=-1,io_max_combine_limit=16)
def signed(x,b):return x-(1<<b) if x>>(b-1) else x
def evaluate(**changes):
 if changes.keys()-DEFAULTS.keys():raise ValueError('unknown input')
 p=DEFAULTS|changes
 # Conservative experiment domain; not a complete GUC validation contract.
 for k,v in p.items():
  if type(v)!=int or not -(1<<31)<=v<(1<<31):raise ValueError(k)
 if not (16<=p['shared_buffers']<=1048576 and 1<=p['max_connections']<=10000 and 1<=p['autovacuum_worker_slots']<=256 and 0<=p['max_worker_processes']<=256 and 0<=p['max_wal_senders']<=256 and p['wal_segment_size'] in [2**i for i in range(20,31)] and (p['io_max_concurrency']==-1 or 1<=p['io_max_concurrency']<=64) and 1<=p['io_max_combine_limit']<=32):raise ValueError('outside experiment domain')
 vals=[]
 for n in G['nodes']:
  op=n['op']; b=n['bits']; mask=(1<<b)-1; a=[vals[i] for i in n['args']]
  if op=='const':v=n['value']
  elif op=='input':v=p[n['name']]
  elif op in ('add','sub','mul','and','or','xor'):
   f={'add':o.add,'sub':o.sub,'mul':o.mul,'and':o.and_,'or':o.or_,'xor':o.xor}[op];v=f(*a)
   if 'nuw' in n['flags'] and not 0<=v<=mask:raise ValueError('nuw')
   if 'nsw' in n['flags'] and not -(1<<(b-1))<=f(*(signed(x,b) for x in a))<(1<<(b-1)):raise ValueError('nsw')
  elif op in ('udiv','sdiv'):
   x,y=a if op=='udiv' else [signed(x,b) for x in a];v=(abs(x)//abs(y))*(-1 if (x<0)!=(y<0) else 1)
   if op=='sdiv' and not -(1<<(b-1))<=v<(1<<(b-1)):raise ValueError('sdiv overflow')
   if 'exact' in n['flags'] and x%y:raise ValueError('nonexact division')
  elif op in ('zext','sext','trunc'):
   v=signed(a[0],n['from_bits']) if op=='sext' else a[0]
   if n['nonnegative'] and signed(a[0],n['from_bits'])<0:raise ValueError('nneg')
  elif op in ('smin','smax','umin','umax'):v=(min if op.endswith('min') else max)(*(signed(x,b) if op[0]=='s' else x for x in a))
  elif op=='icmp':
   pred=n['pred'];x,y=[signed(x,n['operand_bits']) for x in a] if pred.startswith('s') else a;v={'eq':o.eq,'ne':o.ne,'gt':o.gt,'ge':o.ge,'lt':o.lt,'le':o.le}[pred[-2:]](x,y)
  elif op=='select':v=a[1] if a[0] else a[2]
  elif op in ('overflow_add','overflow_mul'):v=(sum(a) if op.endswith('add') else a[0]*a[1])>=1<<n['operand_bits']
  else:raise ValueError(op)
  vals.append(v&mask)
 for g in G['guards']:
  if bool(vals[g['node']])!=g['want']:raise ValueError(g['source'])
 return {k:vals[i] for k,i in G['outputs'].items()}
if __name__=='__main__':
 import sys
 print(json.dumps(evaluate(**{k:int(v) for k,v in (a.split('=',1) for a in sys.argv[1:])}),indent=2))
