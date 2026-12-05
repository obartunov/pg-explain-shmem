"""Pure Python evaluator for the selected LLVM DAG; select is lazy for poison.
This is not a general LLVM interpreter or PostgreSQL configuration validator.
"""
import json,operator as o
from functools import lru_cache
from pathlib import Path
G=json.loads(Path(__file__).with_name('graph.json').read_text())
def signed(v,b):return v-(1<<b) if v>>(b-1) else v
def evaluate(MaxBackends=136,max_prepared_xacts=0,max_locks_per_xact=128):
 p=locals().copy()
 for k,v in p.items():
  if type(v)!=int or not 0<=v<=1000000:raise ValueError(k)
 if not 1<=MaxBackends<=262143 or max_locks_per_xact<1:raise ValueError('outside sizing domain')
 @lru_cache(None)
 def val(i):
  n=G['nodes'][i];op=n['op'];b=n['bits'];mask=(1<<b)-1;flags=n.get('flags',[])
  if op=='select':return val(n['args'][1 if val(n['args'][0]) else 2])
  a=[val(j) for j in n['args']]
  if op=='const':v=n['value']
  elif op=='input':v=p[n['name']]
  elif op in ('add','sub','mul','shl','and','or','xor'):
   if op=='shl' and a[1]>=b:raise ValueError('poison shift')
   f={'add':o.add,'sub':o.sub,'mul':o.mul,'shl':o.lshift,'and':o.and_,'or':o.or_,'xor':o.xor}[op];v=f(*a)
   if 'nuw' in flags and not 0<=v<=mask:raise ValueError('nuw poison')
   if 'nsw' in flags:
    x,y=[signed(x,b) for x in a];sv=f(x,y)
    if not -(1<<(b-1))<=sv<(1<<(b-1)):raise ValueError('nsw poison')
  elif op in ('lshr','ashr'):
   x,y=a
   if y>=b:raise ValueError('poison shift')
   if 'exact' in flags and x&((1<<y)-1):raise ValueError('inexact shift')
   v=(signed(x,b) if op=='ashr' else x)>>y
  elif op in ('udiv','sdiv'):
   x,y=a if op=='udiv' else [signed(t,b) for t in a]
   if not y or (op=='sdiv' and x==-(1<<(b-1)) and y==-1):raise ValueError('invalid division')
   if 'exact' in flags and x%y:raise ValueError('inexact division')
   v=abs(x)//abs(y)*(-1 if (x<0)!=(y<0) else 1)
  elif op in ('zext','sext','trunc'):v=signed(a[0],n['from_bits']) if op=='sext' else a[0]
  elif op in ('smin','smax','umin','umax'):v=(min if op.endswith('min') else max)(*(signed(t,b) if op[0]=='s' else t for t in a))
  elif op=='icmp':
   pred=n['pred'];x,y=[signed(t,n['operand_bits']) for t in a] if pred.startswith('s') else a;v={'eq':o.eq,'ne':o.ne,'gt':o.gt,'ge':o.ge,'lt':o.lt,'le':o.le}[pred[-2:]](x,y)
  elif op=='ctlz':
   if a[0]==0 and a[1]:raise ValueError('ctlz zero poison')
   v=b-a[0].bit_length()
  elif op in ('overflow_add','overflow_mul'):v=(sum(a) if op.endswith('add') else a[0]*a[1])>=1<<n['operand_bits']
  else:raise ValueError(op)
  return v&mask
 for g in G['guards']:
  if bool(val(g['node']))!=g['want']:raise ValueError('guard '+g['source'])
 return [(r['name'],val(r['size']),r['alignment']) for r in G['requests']]
if __name__=='__main__':
 import sys
 print(json.dumps(evaluate(**{k:int(v) for k,v in (s.split('=',1) for s in sys.argv[1:])}),indent=2))
