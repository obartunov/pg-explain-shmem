"""Extract a finite, typed SSA expression graph from a selected success-path slice.
Reject unsupported operations/control flow rather than approximate them.
"""
import json,re,hashlib
from pathlib import Path
import llvmlite.binding as llvm
P=Path(__file__).resolve().parent
mods={k:llvm.parse_assembly((P/(k+'.ll')).read_text()) for k in ('aio','wal','backends','math')}
for m in mods.values():m.verify()
class Graph:
 def __init__(self):self.nodes=[];self.cache={};self.guards=[];self.globals={}
 def n(self,op,bits,args=(),**kw):
  data=dict(op=op,bits=bits,args=list(args),**kw);key=json.dumps(data,sort_keys=True)
  if key not in self.cache:self.cache[key]=len(self.nodes);self.nodes.append(data)
  return self.cache[key]
 def c(self,b,v):return self.n('const',b,value=v)
 def inp(self,n,b=32):return self.n('input',b,name=n)
 def guard(self,node,want,source):
  d=dict(node=node,want=want,source=source)
  if d not in self.guards:self.guards.append(d)
 def run(self,key,fn,arguments=()):
  f=mods[key].get_function(fn); env=dict(zip(f.arguments,arguments,strict=True)); blocks=list(f.blocks);block=blocks[0]; seen=set()
  def get(o):
   if o in env:return env[o]
   if o.is_constant and re.fullmatch(r'i\d+',str(o.type)):return self.c(int(str(o.type)[1:]),o.get_constant_value())
   raise ValueError(('unresolved operand',str(o)))
  def bits(i):return int(str(i.type)[1:])
  def error(b):
   ins=list(b.instructions)
   return len(ins)==2 and ins[0].opcode=='call' and ins[-1].opcode=='unreachable' and list(ins[0].operands)[-1].name in {'ExceptionalCondition','InitializeMaxBackends.cold.1','mul_size_error','add_size_error'}
  while True:
   assert block not in seen,('loop',fn);seen.add(block)
   for i in block.instructions:
    op=i.opcode; a=list(i.operands); st=str(i).strip(); anchor=fn+': '+st.split(', !')[0]
    if op=='load':
     assert a[0].name in self.globals,('unbound global',a[0].name);env[i]=self.globals[a[0].name]
    elif op=='store':
     assert a[1].name=='MaxBackends';self.globals[a[1].name]=get(a[0])
    elif op in ('add','sub','mul','sdiv','udiv','and','or','xor'):
     env[i]=self.n(op,bits(i),[get(x) for x in a],flags=re.findall(r'\b(?:nsw|nuw|exact)\b',st))
    elif op in ('zext','sext','trunc'):
     env[i]=self.n(op,bits(i),[get(a[0])],from_bits=int(str(a[0].type)[1:]),nonnegative=' nneg ' in st)
    elif op=='icmp':env[i]=self.n('icmp',1,[get(x) for x in a],pred=re.search(r'icmp (\w+)',st)[1],operand_bits=int(str(a[0].type)[1:]))
    elif op=='call':
     name=a[-1].name;args=[get(x) for x in a[:-1]]
     if name in ('mul_size','add_size'):env[i]=self.run('math',name,args)
     elif re.fullmatch(r'llvm\.[su](min|max)\.i\d+',name):env[i]=self.n(name.split('.')[1],bits(i),args)
     elif re.fullmatch(r'llvm\.u(add|mul)\.with\.overflow\.i\d+',name):
      b=int(name.rsplit('i',1)[1]);operation=name.split('.')[1][1:];env[i]=(self.n(operation,b,args,flags=[]),self.n('overflow_'+operation,1,args,operand_bits=b))
     else:raise ValueError(('unsupported call',name))
    elif op=='extractvalue':env[i]=get(a[0])[int(re.search(r', (\d+)$',st)[1])]
    elif op=='br':
     assert len(a)==3;false,true=(next(b for b in blocks if b==x) for x in a[1:]); assert error(false)^error(true),('non-error branch',st);want=error(false);self.guard(get(a[0]),want,anchor);block=next(b for b in blocks if b==(true if want else false));break
    elif op=='ret':return get(a[0]) if a else None
    else:raise ValueError(('unsupported instruction',st))
   else:raise ValueError('missing terminator')

G=Graph();aliases={'NBuffers':'shared_buffers','MaxConnections':'max_connections','autovacuum_worker_slots':'autovacuum_worker_slots','max_worker_processes':'max_worker_processes','max_wal_senders':'max_wal_senders','wal_segment_size':'wal_segment_size','io_max_concurrency':'io_max_concurrency','io_max_combine_limit':'io_max_combine_limit'}
G.globals={k:G.inp(v) for k,v in aliases.items()};G.globals['MaxBackends']=G.c(32,0)
G.run('backends','InitializeMaxBackends');outputs={'MaxBackends':G.globals['MaxBackends']}
outputs['auto_wal_buffers']=G.run('wal','graph_XLOGChooseNumBuffers')
outputs['auto_io_max_concurrency']=G.run('aio','graph_AioChooseMaxConcurrency')
# Explicit composition boundary: derived from AioShmemRequest's -1 branch;
# this selector is not automatically lifted from the startup/GUC write path.
raw=G.globals['io_max_concurrency']; is_auto=G.n('icmp',1,[raw,G.c(32,-1)],pred='eq',operand_bits=32)
G.globals['io_max_concurrency']=G.n('select',32,[is_auto,outputs['auto_io_max_concurrency'],raw]);outputs['effective_io_max_concurrency']=G.globals['io_max_concurrency']
for name,fn in [('AioBackend','AioBackendShmemSize'),('AioHandle','AioHandleShmemSize'),('AioHandleIOV','AioHandleIOVShmemSize'),('AioHandleData','AioHandleDataShmemSize')]:outputs[name]=G.run('aio','graph_'+fn)
# Dependency graph per output, structural (not a claim of influence everywhere).
def deps(i):
 n=G.nodes[i];return {n['name']} if n['op']=='input' else set().union(*(deps(x) for x in n['args']))
model={'schema':'typed-expression-dag-v1','baseline':'f03a0f879631d2e310f01d9bf0016d5298f4dbe0','scope':'partial core; normalized inputs; four AIO area sizes, auto WAL buffers and derived process/concurrency state','composition':['explicit -1 AIO selector; MaxBackends initially zero'],'nodes':G.nodes,'outputs':outputs,'guards':G.guards,'dependencies':{k:sorted(deps(i)) for k,i in outputs.items()},'ir_sha256':{k:hashlib.sha256((P/(k+'.ll')).read_bytes()).hexdigest() for k in mods}}
(P/'graph.json').write_text(json.dumps(model,indent=2)+'\n');print(len(G.nodes),'nodes',len(G.guards),'guards',len(outputs),'outputs');print(json.dumps(model['dependencies'],indent=2))
