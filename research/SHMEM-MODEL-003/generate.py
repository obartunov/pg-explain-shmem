from pathlib import Path
import re, json, subprocess as sp, concurrent.futures as cf, sys
kit=Path('/tmp/pg-dev-kit'); src=kit/'src'; out=Path(__file__).parent
flags=['gcc','-D_GNU_SOURCE','-I'+str(src/'src/include'),'-I'+str(kit/'install/include/postgresql/server'),'-I'+str(kit/'install/include/postgresql/internal'),'-O2','-fPIC','-flto','-fvisibility=hidden','-ffunction-sections','-fdata-sections']
# Preprocess registry to honour #ifdef using the exact configured headers.
pre=sp.check_output(flags+['-E','-P','-x','c','-'],input='#include "postgres.h"\n#define PG_SHMEM_SUBSYSTEM(x) MODEL_ROOT(x)\n#include "storage/subsystemlist.h"\n',text=True)
roots=re.findall(r'MODEL_ROOT\((\w+)\)',pre)
files=list((src/'src/backend').rglob('*.c')); definitions={}
for p in files:
 s=p.read_text(errors='replace')
 for m in re.finditer(r'const\s+(?:struct\s+)?ShmemCallbacks\s+(\w+)\s*=\s*\{([^}]+)\}',s,re.S):
  if m[1] not in roots:continue
  f=re.search(r'\.request_fn\s*=\s*(\w+)',m[2]);assert f,(p,m[1]);definitions[m[1]]=(p,f[1])
assert set(roots)==set(definitions),(set(roots)-set(definitions))
wrappers={}
for r in roots:
 p,f=definitions[r];wrappers.setdefault(p,[]).append(f'void model_root_{r}(void) {{ {f}(NULL); }}')
# Additional original functions required by preconditions and aggregation.
for f in ['utils/init/postinit','utils/hash/dynahash','storage/ipc/shmem_hash','storage/ipc/ipci','storage/ipc/shmem','port/posix_sema','storage/aio/aio','storage/aio/method_worker','storage/aio/method_sync','postmaster/pmchild','utils/mmgr/dsa','access/transam/slru']:
 p=src/'src/backend'/f'{f}.c'; assert p.is_file(),p;wrappers.setdefault(p,[])
# Native allocator math from the source, with private list supplied by the adapter.
p=src/'src/backend/storage/ipc/shmem.c'
wrappers[p].append('''extern Size CalculateShmemSize(void); Size model_native_total(ShmemStructOpts **opts, int n) {
 ShmemRequest reqs[n]; ListCell cells[n]; List l={.type=T_List,.length=n,.max_length=n,.elements=cells};
 for(int i=0;i<n;i++){ reqs[i]=(ShmemRequest){.options=opts[i]}; cells[i].ptr_value=&reqs[i]; }
 pending_shmem_requests=&l; Size size=CalculateShmemSize(); pending_shmem_requests=NULL; return size;
}''')
# Avoid the real callback registration/initialization by calling precisely the request roots.
(out/'roots.h').write_text('\n'.join(f'extern void model_root_{r}(void);' for r in roots)+'\nstatic void model_roots(void){\n'+'\n'.join(f' model_root_{r}();' for r in roots)+'\n}\n')
(out/'roots.json').write_text(json.dumps([{'registry':r,'file':str(definitions[r][0].relative_to(src)),'request':definitions[r][1]} for r in roots],indent=2)+'\n')
# Only replace API at the boundary; leave size formulas and original functions untouched. Rename the original request sink so it can be dropped at link time.
# Avoid accidental substitution of exported globals, keep distinct source object filenames.
def compile_one(k):
 p,extra=k; name=str(p.relative_to(src)).replace('/','_')[:-2]; w=out/(name+'.c'); o=out/(name+'.o');
 s=f'#include "{p}"\n'+'\n'.join(extra)+'\n'
 if p.name=='shmem.c':s='#define ShmemRequestInternal model_unused_ShmemRequestInternal\n#define ShmemRequestStructWithOpts model_unused_ShmemRequestStructWithOpts\n'+s
 w.write_text(s); proc=sp.run(flags+['-c',str(w),'-o',str(o)],capture_output=True,text=True);(out/(name+'.log')).write_text(proc.stdout+proc.stderr);return (name,proc.returncode)
with cf.ThreadPoolExecutor(max_workers=5) as pool:
 for n,rc in pool.map(compile_one,wrappers.items()): print(n,rc,flush=True)
print('ROOTS',len(roots),'TRANSLATION UNITS',len(wrappers))
