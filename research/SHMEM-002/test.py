#!/usr/bin/env python3
"""SHMEM-002: dedicated restored lab only; never use a real cluster.
Initialize the two lab clusters with initdb --wal-segsize=1/16, per README.
Compare every sizing row with the offline full explain path and stock startup.
"""
import os, subprocess as sp, hashlib, shlex, json
from pathlib import Path
ROOT=Path('/tmp/shmem-lab'); B=Path('/tmp/pg-dev-kit/install/bin'); PG=B/'postgres'; STOCK=B/'postgres.stock'
OUT=Path(__file__).resolve().parent/'runtime'; OUT.mkdir(exist_ok=True)
D0=ROOT/'empty'; SOCK=ROOT/'sock'; PORT='55433'
COMMON=['shared_buffers=128MB','max_connections=100','autovacuum_worker_slots=16','dynamic_shared_memory_type=posix','huge_pages=off','listen_addresses=','unix_socket_directories='+str(SOCK),'unix_socket_permissions=0700','port='+PORT]
CASES={
 'default':[], 'buffers512':['shared_buffers=512MB'], 'connections300':['max_connections=300'],
 'locks256':['max_locks_per_transaction=256'], 'wal16mb':['wal_buffers=16MB'],
 'dsm32mb':['min_dynamic_shared_memory=32MB'], 'io-sync':['io_method=sync'],
 'io-worker':['io_method=worker','io_max_concurrency=32'],
 'logical0':['max_logical_replication_workers=0'], 'prepared':['max_prepared_transactions=100'],
 'mix':['shared_buffers=512MB','max_connections=300','max_locks_per_transaction=256','io_max_concurrency=32','min_dynamic_shared_memory=32MB'],
}
ENV=os.environ.copy(); ENV.pop('PGDATA',None); ENV['LC_ALL']='C'
def cmd(label,args,cwd=D0,env=None,ok=True):
 a=list(map(str,args)); a=(['runuser','-u','oai','--']+a if os.getuid()==0 else a)
 p=sp.run(a,cwd=cwd,env=env or ENV,text=True,capture_output=True,timeout=30)
 (OUT/(label+'.stdout')).write_text(p.stdout); (OUT/(label+'.stderr')).write_text(p.stderr); (OUT/(label+'.rc')).write_text(str(p.returncode)+'\n')
 assert (p.returncode==0)==ok,(label,p.returncode,p.stderr,p.stdout[:150]); return p

def args(options):return [a for x in options for a in ('-c',x)]
def rows(s):
 r=[]; meta={}
 for line in s.splitlines()[1:]:
  c=line.split('\t');
  if len(c)==4:r.append((c[0],int(c[1]),int(c[2]),c[3]))
  elif len(c)==2:meta[c[0]]=c[1]
  else:raise AssertionError(line)
 assert sum(x[2] for x in r)==int(meta['Total bytes'])
 return r,meta

def start(d,opts,label):
 assert not (d/'postmaster.pid').exists()
 cmd(label+'-start',[B/'pg_ctl','-D',d,'-p',STOCK,'-l',ROOT/'clusters'/'server.log','-o',shlex.join(opts),'-w','start'])
def stop(d,label):cmd(label+'-stop',[B/'pg_ctl','-D',d,'-m','fast','-w','stop'])
def sql(label,q):return cmd(label,[B/'psql','-X','-At','-v','ON_ERROR_STOP=1','-h',SOCK,'-p',PORT,'-d','postgres','-U','oai','-c',q]).stdout.strip()

for w in [1,16]:
 d=ROOT/'clusters'/('wal'+str(w)); assert (d/'PG_VERSION').is_file() and not (d/'postmaster.pid').exists();
 # Deliberately empty config, both paths use the same compiled defaults and explicit CLI options.
 (d/'postgresql.conf').write_text('# SHMEM-002 lab: all sizing inputs on command line\n')
 (d/'postgresql.auto.conf').write_text('# SHMEM-002 lab\n')
 for name,extra in CASES.items():
  label=f'wal{w}-{name}'; opts=args(COMMON+extra)
  a=cmd(label+'-core',[PG,'--explain-shmem=core',f'--estimate-wal-segment-size={w}MB',*opts]); assert not list(D0.iterdir())
  rr,mm=rows(a.stdout); assert mm['Scope'].startswith('core-only') and int(mm['WAL segment size bytes'])==w*1024*1024
  b=cmd(label+'-full',[PG,'-D',d,'--explain-shmem',*opts]); r2,m2=rows(b.stdout)
  assert rr==r2,(label,[(i,j) for i,j in zip(rr,r2) if i!=j]); assert all(mm[k]==m2[k] for k in m2)
  for g,v in [('shared_memory_size',str((int(mm['Total bytes'])+1048575)//1048576)),('shared_memory_size_in_huge_pages',mm['Huge pages required'])]:
   assert cmd(label+'-'+g,[STOCK,'-D',d,'-C',g,*opts]).stdout.strip()==v
  actual='not run'
  if name in ('default','buffers512','mix'):
   start(d,opts,label)
   try:
    old=(d/'postmaster.pid').read_bytes()
    assert sql(label+'-actual','select sum(allocated_size) from pg_shmem_allocations')==mm['Total bytes']; actual='exact'
    # Live PGDATA is explicitly in the environment; core-only mode must ignore it.
    env=ENV.copy(); env['PGDATA']=str(d)
    c=cmd(label+'-live-core',[PG,'--explain-shmem=core',f'--estimate-wal-segment-size={w}MB',*opts],cwd=d,env=env)
    assert c.stdout==a.stdout and (d/'postmaster.pid').read_bytes()==old
    assert sql(label+'-live-query','select 1')=='1'
   finally: stop(d,label)
  assert not (d/'postmaster.pid').exists()
  print(f'PASS {label}: {mm["Total bytes"]} bytes, {mm["Huge pages required"]} pages, {len(rr)} rows identical, stock actual={actual}',flush=True)

for name,extra in [('bad-seg',['--estimate-wal-segment-size=3MB']),('preload',['-c','shared_preload_libraries=pg_stat_statements']),('D',['-D',ROOT/'clusters/wal16']),('config',['-c','config_file=/not-a-config']),('data-directory',['-c','data_directory=/not-a-data-directory']),('C',['-C','shared_memory_size'])]:
 p=cmd('negative-'+name,[PG,'--explain-shmem=core',*extra],ok=False); assert 'Total bytes' not in p.stdout; print('PASS rejected',name,flush=True)
# Negative control: core sizing is not proof of full startup validity.
opts=args(COMMON+['min_wal_size=2MB']); d=ROOT/'clusters/wal16'
a=cmd('invalid-startup-core',[PG,'--explain-shmem=core',*opts]); b=cmd('invalid-startup-full',[PG,'-D',d,'--explain-shmem',*opts],ok=False)
print('COUNTEREXAMPLE: core estimate accepts min_wal_size=2MB while full startup rejects:',b.stderr.strip(),flush=True)
assert not list(D0.iterdir())
