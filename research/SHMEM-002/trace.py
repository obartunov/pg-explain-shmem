#!/usr/bin/env python3
"""Trace a dedicated local estimation process; run as the lab owner."""
import os, json, threading, frida, sys
from pathlib import Path
os.chdir('/tmp/shmem-lab/empty')
os.environ.pop('PGDATA',None)
pg='/tmp/pg-dev-kit/install/bin/postgres'
args=[pg,'--explain-shmem=core','--estimate-wal-segment-size=1MB','-c','shared_buffers=512MB']
if len(sys.argv)>1 and sys.argv[1]=='full':
 args=[pg,'-D','/tmp/shmem-lab/clusters/wal1','--explain-shmem','-c','shared_buffers=512MB']
print('uid',os.getuid(),'version',frida.__version__,'argv',args,flush=True)
d=frida.get_local_device(); done=threading.Event()
def output(pid,fd,data):
 if data: print(json.dumps({'stream':fd,'text':data.decode(errors='replace')}),flush=True)
d.on('output',output); pid=d.spawn(args,stdio='pipe'); print('pid',pid,flush=True)
s=d.attach(pid); s.on('detached',lambda *a:(print('detached',a,flush=True),done.set()))
j='''let seq=0;
const ns=['SelectConfigFiles','checkDataDir','ChangeToDataDir','CreateDataDirLockFile','LocalProcessControlFile','ReadControlFile','RegisterBuiltinShmemCallbacks','ApplyLauncherRegister','process_shared_preload_libraries','load_libraries','InitializeMaxBackends','InitPostmasterChildSlots','InitializeFastPathLocks','process_shmem_requests','ShmemCallRequestCallbacks','ShmemRequestInternal','XLOGChooseNumBuffers','XLOGShmemRequest','AioShmemRequest','GetHugePageSize','InitializeShmemGUCsWithReport','ShmemGetRequestedSizeWithReport','CreateSharedMemoryAndSemaphores','ShmemInitRequested','UnlinkLockFiles'];
for(const n of ns){const a=DebugSymbol.fromName(n).address;if(a.isNull()){send({missing:n});continue;}send({hook:n,address:a.toString()});Interceptor.attach(a,{onEnter(args){let r={seq:++seq,fn:n};if(n==='ShmemRequestInternal'){try{r.name=args[0].readPointer().readCString();}catch(e){r.error=String(e)};r.stack=Thread.backtrace(this.context,Backtracer.ACCURATE).slice(0,7).map(x=>DebugSymbol.fromAddress(x).toString())}send(r)}})}'''
script=s.create_script(j);script.on('message',lambda m,data:print(json.dumps(m),flush=True));script.load();d.resume(pid)
assert done.wait(10),'trace timeout'
