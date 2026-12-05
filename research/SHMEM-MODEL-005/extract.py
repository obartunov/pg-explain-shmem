#!/usr/bin/env python3
"""Lift a selected, straight-line LLVM success-path into a typed DAG.
Registration scalarization is explicit; hash entry widths are discovered from IR.
Unsupported operations, data-dependent control flow and pointers fail closed.
"""
import hashlib,json,re,subprocess
from pathlib import Path
import llvmlite.binding as llvm
P=Path(__file__).resolve().parent
SRC=Path('/tmp/pg-dev-kit/src')
FLAGS=['clang','-D_GNU_SOURCE','-I'+str(SRC/'src/include'),'-I'+str(SRC/'src/backend'),'-I/tmp/pg-dev-kit/install/include/postgresql/server','-O2','-Wno-ignored-attributes','-S','-emit-llvm']
def compile_ir(name):
 subprocess.run(FLAGS+[str(P/(name+'_probe.c')),'-o',str(P/(name+'.ll'))],check=True)
 m=llvm.parse_assembly((P/(name+'.ll')).read_text());m.verify();return m
class Graph:
 def __init__(self):self.nodes=[];self.cache={};self.guards=[];self.requests=[];self.mods={};self.globals={}
 def n(self,op,b,args=(),**kw):
  d=dict(op=op,bits=b,args=list(args),**kw);k=json.dumps(d,sort_keys=True)
  if k not in self.cache:self.cache[k]=len(self.nodes);self.nodes.append(d)
  return self.cache[k]
 def c(self,b,v):return self.n('const',b,value=v)
 def inp(self,name):return self.n('input',32,name=name)
 def const(self,i):
  n=self.nodes[i]
  if n['op']!='const':raise ValueError('nonconstant descriptor')
  return n['value']
 def run(self,key,fn,arguments=(),capture=False):
  f=self.mods[key].get_function(fn);env=dict(zip(f.arguments,arguments,strict=True));blocks=list(f.blocks);block=blocks[0];seen=set()
  def get(a):
   if a in env:return env[a]
   if a.is_constant and re.fullmatch(r'i\d+',str(a.type)):return self.c(int(str(a.type)[1:]),a.get_constant_value())
   raise ValueError(('unresolved operand',str(a)))
  def bits(i):return int(str(i.type)[1:])
  def error(b):
   ins=list(b.instructions)
   return len(ins)==2 and ins[0].opcode=='call' and ins[-1].opcode=='unreachable' and list(ins[0].operands)[-1].name in {'add_size_error','mul_size_error'}
  while True:
   if block in seen:raise ValueError('loop not lifted')
   seen.add(block)
   for i in block.instructions:
    op=i.opcode;a=list(i.operands);st=str(i).strip()
    if op=='load':env[i]=self.globals[a[0].name]
    elif op in ('add','sub','mul','sdiv','udiv','and','or','xor','shl','lshr','ashr'):
     env[i]=self.n(op,bits(i),[get(x) for x in a],flags=re.findall(r'\b(?:nsw|nuw|exact)\b',st))
    elif op in ('zext','sext','trunc'):env[i]=self.n(op,bits(i),[get(a[0])],from_bits=int(str(a[0].type)[1:]))
    elif op=='icmp':env[i]=self.n(op,1,[get(x) for x in a],pred=re.search(r'icmp (\w+)',st)[1],operand_bits=int(str(a[0].type)[1:]))
    elif op=='select':env[i]=self.n(op,bits(i),[get(x) for x in a])
    elif op=='call':
     name=a[-1].name
     if capture and name in ('model_hash','model_struct'):
      # String constants only, no arbitrary pointer evaluation.
      string=str(next(v for v in self.mods[key].global_variables if v.name==a[0].name));m=re.search(r'c"([^"\\]+)\\00"',string)
      if not m:raise ValueError(('name',string))
      v=[get(x) for x in a[1:-1]];self.requests.append(dict(name=m[1],kind=name,size_or_entries=v[0],entry_size=self.const(v[1]) if name=='model_hash' else None,alignment=self.const(v[-1])))
      continue
     args=[get(x) for x in a[:-1]]
     if name in ('mul_size','add_size'):env[i]=self.run('math',name,args)
     elif re.fullmatch(r'llvm\.[su](min|max)\.i\d+',name):env[i]=self.n(name.split('.')[1],bits(i),args)
     elif re.fullmatch(r'llvm\.ctlz\.i\d+',name):env[i]=self.n('ctlz',bits(i),args)
     elif re.fullmatch(r'llvm\.u(add|mul)\.with\.overflow\.i\d+',name):
      b=int(name.rsplit('i',1)[1]);operation=name.split('.')[1][1:];env[i]=(self.n(operation,b,args,flags=[]),self.n('overflow_'+operation,1,args,operand_bits=b))
     else:raise ValueError(('call',name))
    elif op=='extractvalue':env[i]=get(a[0])[int(re.search(r', (\d+)$',st)[1])]
    elif op=='br':
     if len(a)!=3:raise ValueError('unexpected unconditional branch')
     false,true=(next(b for b in blocks if b==x) for x in a[1:]);
     if not error(false)^error(true):raise ValueError('non-error branch')
     want=error(false);self.guards.append(dict(node=get(a[0]),want=want,source=fn));block=true if want else false;break
    elif op=='ret':return get(a[0]) if a else None
    else:raise ValueError(('instruction',st))
   else:raise ValueError('missing terminator')

def main():
 g=Graph();g.mods['lock']=compile_ir('lock');g.mods['math']=compile_ir('math')
 g.globals={k:g.inp(k) for k in ('MaxBackends','max_prepared_xacts','max_locks_per_xact')};g.run('lock','graph_locks',capture=True)
 # Constant specialization eliminates choose_nelem_alloc()'s loop. Compiler, not Python, calculates the allocation granularity.
 widths=sorted({r['entry_size'] for r in g.requests if r['entry_size'] is not None})
 (P/'hash_probe.c').write_text('#include "postgres.h"\n__attribute__((always_inline)) Size hash_estimate_size(int64 n, Size entry);\n#include "utils/hash/dynahash.c"\n'+''.join(f'Size graph_hash_{w}(int64 n) {{return hash_estimate_size(n,{w});}}\n' for w in widths))
 g.mods['hash']=compile_ir('hash');out=[]
 for r in g.requests:
  size=r['size_or_entries']
  if r['kind']=='model_hash':size=g.run('hash','graph_hash_'+str(r['entry_size']),[size])
  out.append({**r,'size':size})
 model=dict(schema='typed-lock-dag-v1',baseline='f03a0f879631d2e310f01d9bf0016d5298f4dbe0',scope='LockManagerShmemRequest; normalized MaxBackends; fixed x86-64 build',nodes=g.nodes,guards=g.guards,requests=out,ir_sha256={k:hashlib.sha256((P/(k+'.ll')).read_bytes()).hexdigest() for k in g.mods})
 (P/'graph.json').write_text(json.dumps(model,separators=(',',':'))+'\n');print(len(g.nodes),'nodes',len(g.guards),'guards',widths,out)
if __name__=='__main__':main()
