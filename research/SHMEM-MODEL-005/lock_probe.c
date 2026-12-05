#include "postgres.h"
#include "storage/shmem.h"
extern void model_hash(const char *, int64, Size, Size);
extern void model_struct(const char *, Size, Size);
#undef ShmemRequestHash
#undef ShmemRequestStruct
#define ShmemRequestHash(...) do { const ShmemHashOpts o = {__VA_ARGS__}; model_hash(o.name,o.nelems,o.hash_info.entrysize,o.base.alignment); } while (0)
#define ShmemRequestStruct(...) do { const ShmemStructOpts o = {__VA_ARGS__}; model_struct(o.name,o.size,o.alignment); } while (0)
#include "storage/lmgr/lock.c"
void graph_locks(void) { LockManagerShmemRequest(NULL); }
