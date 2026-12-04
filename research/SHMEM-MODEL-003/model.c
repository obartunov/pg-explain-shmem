#include "postgres.h"
#include "miscadmin.h"
#include "storage/shmem.h"
#include "storage/shmem_internal.h"
#include "utils/guc.h"
#include "utils/memutils.h"
#include "access/xlog.h"
#include "access/twophase.h"
#include "storage/bufmgr.h"
#include "storage/lock.h"
#include "storage/predicate.h"
#include "storage/proc.h"
#include "storage/s_lock.h"
#include "storage/latch.h"
#include "storage/dsm_impl.h"
#include "storage/aio.h"
#include "storage/aio_internal.h"
#include "postmaster/autovacuum.h"
#include "postmaster/postmaster.h"
#include "replication/walsender.h"
#include "replication/logicallauncher.h"
#include "port/pg_bitutils.h"
#include "roots.h"
#undef printf
#undef fprintf
#undef snprintf
extern Size model_native_total(ShmemStructOpts **opts, int n);
extern void assign_io_method(int,void*);
extern bool check_wal_buffers(int *, void **, GucSource);
MemoryContext TopMemoryContext = NULL;
MemoryContext CurrentMemoryContext = NULL;
static ShmemStructOpts opts[512];static ShmemStructOpts *ptrs[512];static int count;
void *MemoryContextAlloc(MemoryContext context, Size size) { void *p=malloc(size); if(!p) abort(); return p; }
static void capture(const ShmemStructOpts *o){if(o->size<=0||count>=512) abort();for(int i=0;i<count;i++)if(!strcmp(opts[i].name,o->name))abort(); opts[count]=(ShmemStructOpts){.name=o->name,.size=o->size,.alignment=o->alignment};ptrs[count]=&opts[count];count++;}
void ShmemRequestInternal(ShmemStructOpts *o, ShmemRequestKind k) {capture(o);free(o);}
void ShmemRequestStructWithOpts(const ShmemStructOpts *o){capture(o);}
void SetConfigOption(const char *n,const char *v,GucContext c,GucSource s){ if(!strcmp(n,"wal_buffers")) XLOGbuffers=atoi(v);else if(!strcmp(n,"io_max_concurrency"))io_max_concurrency=atoi(v);else if(!strcmp(n,"transaction_buffers"))transaction_buffers=atoi(v);else if(!strcmp(n,"commit_timestamp_buffers"))commit_timestamp_buffers=atoi(v);else if(!strcmp(n,"subtransaction_buffers"))subtransaction_buffers=atoi(v);else {fprintf(stderr,"unexpected SetConfigOption %s\n",n);abort();} }
void ExceptionalCondition(const char *c,const char *f,int l){fprintf(stderr,"assert: %s %s:%d\n",c,f,l);abort();}
bool errstart(int l,const char*d){fprintf(stderr,"unexpected PG diagnostic %d\n",l);abort();}
bool errstart_cold(int l,const char*d){return errstart(l,d);}
void errfinish(const char*f,int l,const char*fn){abort();}
int errmsg(const char *fmt,...){abort();}
int errmsg_internal(const char *fmt,...){abort();}
int errcode(int c){abort();}
int errdetail(const char* fmt,...){abort();}
int main(int argc,char **argv){if(argc!=17)return 2; NBuffers=atoi(argv[1]); MaxConnections=atoi(argv[2]); autovacuum_worker_slots=atoi(argv[3]); max_worker_processes=atoi(argv[4]); max_wal_senders=atoi(argv[5]); max_prepared_xacts=atoi(argv[6]); max_locks_per_xact=atoi(argv[7]); wal_segment_size=atoi(argv[8]); XLOGbuffers=atoi(argv[9]); max_predicate_locks_per_xact=atoi(argv[10]); EnableHotStandby=atoi(argv[11]); min_dynamic_shared_memory=atoi(argv[12]); io_max_concurrency=atoi(argv[13]); io_method=atoi(argv[14]); io_max_combine_limit=atoi(argv[15]); max_logical_replication_workers=atoi(argv[16]); void *extra=NULL; check_wal_buffers(&XLOGbuffers,&extra,PGC_S_ARGV); InitializeMaxBackends(); InitPostmasterChildSlots(); InitializeFastPathLocks(); assign_io_method(io_method,NULL);model_roots();for(int i=0;i<count;i++)printf("%s\t%zd\t%zu\n",opts[i].name,opts[i].size,opts[i].alignment);printf("TOTAL\t%zu\n",model_native_total(ptrs,count)); return 0;}
int min_dynamic_shared_memory = 0;
void SetLatch(Latch *l){fprintf(stderr,"unexpected runtime SetLatch\n");abort();}
void perform_spin_delay(SpinDelayStatus *s){fprintf(stderr,"unexpected runtime spin delay\n");abort();}
void finish_spin_delay(SpinDelayStatus *s){fprintf(stderr,"unexpected runtime spin finish\n");abort();}
