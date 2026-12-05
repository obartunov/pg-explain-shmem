#include "postgres.h"
#include <stdio.h>
#include "storage/shmem.h"
#undef printf
#undef fprintf
extern void graph_locks(void);
extern int max_locks_per_xact;
int MaxBackends, max_prepared_xacts;
void ShmemRequestHashWithOpts(const ShmemHashOpts *o) { printf("%s\t%zu\t%zu\n",o->name,hash_estimate_size(o->nelems,o->hash_info.entrysize),o->base.alignment); }
void ShmemRequestStructWithOpts(const ShmemStructOpts *o) {printf("%s\t%zu\t%zu\n",o->name,o->size,o->alignment);}
void ExceptionalCondition(const char *c,const char *f,int l){abort();}
bool errstart(int l,const char *d){abort();}
bool errstart_cold(int l,const char *d){abort();}
void errfinish(const char *f,int l,const char *fn){abort();}
int errmsg(const char *f,...){abort();}
int errmsg_internal(const char *f,...){abort();}
int errcode(int c){abort();}
int main(int argc,char **argv){if(argc==3){printf("%zu\n",hash_estimate_size(atoll(argv[1]),atoll(argv[2])));return 0;} if(argc!=4)return 2;MaxBackends=atoi(argv[1]);max_prepared_xacts=atoi(argv[2]);max_locks_per_xact=atoi(argv[3]);graph_locks();return 0;}
