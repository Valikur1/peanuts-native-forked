"""The fork's prefetch loop, tested with modeled driver, gate, memory pressure and queue."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
VKA = ROOT / 'dm/gfx/vk_android'

PRE = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#include "vka_psoguard.h"
#define VLOG(...) ((void)0)
#define VKA_ENV(name, def) (def)
typedef struct { uint64_t h; } prec;
static struct { int dev; } V = {1};
static int g_pcl = 1;
static _Atomic int g_as_depth, g_prep_depth_zero = -1, g_pcl_due, g_pl_due;
static _Atomic uint32_t g_pairs_done, g_learn_done, g_pg_skipped;
static _Atomic uint64_t g_pcl_made, g_pf_set, g_pf_new, g_pf_made, g_pf_ns;
static uint64_t g_pg_skip[2] = {2}, g_pg_floor = 1024; static size_t g_pg_nskip = 1;
static char g_pl_path[] = "learned";
static prec *g_learn; static size_t g_nlearn, g_learn_cap; static pthread_mutex_t g_pl_mu = PTHREAD_MUTEX_INITIALIZER;
static _Atomic uint64_t available = 6000, active_slot, compiled, calls;
static _Atomic int enters, leaves; static int pressure_at_gate;
static void vka_fp_host(const char *s) { (void)s; }
static void pause_point(void) {}
static void pc_open(void) {}
static void pg_open(void) {}
static void pg_slot(int n, uint64_t h) { (void)n; atomic_store(&active_slot, h); }
static int vka_depth_zero(void) { return 0; }
static uint64_t prec_hash(const prec *p) { return p->h; }
static int pl_add(uint64_t h) { (void)h; return 1; }
static int gpl_on(void) { return 1; }
static uint64_t now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint64_t)t.tv_sec * 1000000000ull + t.tv_nsec; }
static uint64_t mem_avail_mb(void) { return atomic_load(&available); }
static int plat_maps_count(int *max) { *max = 1000; return 10; }
static int gate_enter(int a, uint64_t b) { (void)a; (void)b; atomic_fetch_add(&enters, 1); if (pressure_at_gate) atomic_store(&available, 500); return 7; }
static void gate_leave(int tok) { assert(tok == 7); atomic_fetch_add(&leaves, 1); }
static int prog_parts(const prec *r) { assert(atomic_load(&active_slot) == r->h); atomic_fetch_or(&compiled, 1ull << r->h); atomic_fetch_add(&calls, 1); return 1; }
'''

MAIN = r'''
static void send(uint64_t h) { prec p = {h}; pf_push(&p, 1); }
static void wait_learn(unsigned n) {
    for (int i=0; i<5000 && atomic_load(&g_pf_new)<n; i++) usleep(1000);
    assert(atomic_load(&g_pf_new) >= n); usleep(50000);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    if (!strcmp(argv[1], "normal")) {
        send(1); wait_learn(1); send(2); wait_learn(2); send(3); wait_learn(3);
        assert(atomic_load(&calls)==2 && atomic_load(&compiled)==((1ull<<1)|(1ull<<3)));
        assert(atomic_load(&g_pg_skipped)==1 && atomic_load(&g_learn_done)==3);
        assert(atomic_load(&active_slot)==0 && atomic_load(&enters)==2 && atomic_load(&leaves)==2);
    } else if (!strcmp(argv[1], "low")) {
        atomic_store(&available, 500); send(1); wait_learn(1);
        atomic_store(&available, 6000); send(3); wait_learn(2);
        assert(!atomic_load(&calls) && !atomic_load(&enters) && !atomic_load(&g_learn_done));
    } else {
        pressure_at_gate=1; send(1); wait_learn(1);
        assert(!atomic_load(&calls) && atomic_load(&enters)==1 && atomic_load(&leaves)==1 && !atomic_load(&g_learn_done));
    }
    assert(atomic_load(&g_pl_due));
    puts("prefetch guard passed");
    return 0;
}
'''

@unittest.skipUnless(shutil.which('cc'), 'C compiler required')
class PrefetchGuard(unittest.TestCase):
    def test_prefetch_loop(self):
        source = (VKA / 'vka_pso.c').read_text()
        code = source[source.index('typedef struct pf_job'):source.index('void vka_pso_prefetch(')]
        with tempfile.TemporaryDirectory() as td:
            c = Path(td) / 't.c'; exe = Path(td) / 't'
            c.write_text(PRE + code + MAIN)
            flags = os.environ.get('PSO_CFLAGS', '').split()
            subprocess.run(['cc', '-std=gnu11', '-O1', '-pthread', '-I' + str(VKA), *flags, str(c), '-o', str(exe)], check=True)
            for scenario in ('normal', 'low', 'postgate'):
                subprocess.run([str(exe), scenario], check=True, timeout=10)

    def test_guard_open_is_idempotent_and_thread_safe(self):
        source = (VKA / 'vka_pso.c').read_text()
        code = source[source.index('static int g_pg_fd ='):source.index('static void *pp_main(')]
        prefix = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "vka_psoguard.h"
#define VLOG(...) ((void)0)
#define VKA_ENV(name, def) (def)
static char g_pcl_path[1100] = "parts";
'''
        main = r'''
static void *opener(void *p) { (void)p; pg_open(); return 0; }
int main(void) {
    vkpg_inflight f = {.magic=VKPG_MAGIC, .slot={0x5641}};
    int fd=open("parts.inflight",O_RDWR|O_CREAT|O_TRUNC,0600); assert(fd>=0);
    assert(write(fd,&f,sizeof f)==sizeof f); close(fd);
    pthread_t t[8];
    for(int i=0;i<8;i++) assert(!pthread_create(&t[i],0,opener,0));
    for(int i=0;i<8;i++) pthread_join(t[i],0);
    assert(g_pg_nskip==1 && g_pg_skip[0]==0x5641 && g_pg_fd>=0);
    pg_slot(0,0x1234); pg_open();
    assert(pread(g_pg_fd,&f,sizeof f,0)==sizeof f && f.slot[0]==0x1234);
    int sk=open("parts.skip",O_RDONLY); assert(sk>=0);
    uint64_t x[3]; assert(read(sk,x,sizeof x)==sizeof x); close(sk);
    assert(x[0]==VKPG_MAGIC && x[1]==1 && x[2]==0x5641);
    puts("guard open passed"); return 0;
}
'''
        with tempfile.TemporaryDirectory() as td:
            c = Path(td) / 'open.c'; exe = Path(td) / 'open'
            c.write_text(prefix + code + main)
            flags = os.environ.get('PSO_CFLAGS', '').split()
            subprocess.run(['cc', '-std=gnu11', '-O1', '-pthread', '-I' + str(VKA), *flags, str(c), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], cwd=td, check=True, timeout=10)

if __name__ == '__main__': unittest.main()
