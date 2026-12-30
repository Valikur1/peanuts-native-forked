"""Exercise the production worker's batching decisions with a stub replay/scheduler.

This checks worker bookkeeping, not Vulkan synchronization or a device driver.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORKER = ROOT / 'dm/gfx/vk_android/vka_worker.c'
EXEC = ROOT / 'dm/gfx/vk_android/vka_exec.c'
PRE = r'''
#include <stdint.h>
#include <stdatomic.h>
#include <assert.h>
#include <stdio.h>
#define QT_COMMIT 1
static int mode, parked_q, joins, begins, commits, effects; static uint64_t last_reserved, last_signal;
#define VKA_ENV(k, d) mode
#define vka_qtrace(...) ((void)0)
typedef struct { int force, ndef; } qs;
typedef struct { uint64_t serial, fence, frame; int origin_ll, resumed, hi, nh, cont; const uint8_t **h; } qs_sub;
static qs g_qs;
static _Atomic int g_cpu_nwait; static _Atomic uint64_t g_cpu_want;
static uint64_t g_last_serial, g_last_fence;
static int qs_parked(qs *q) { (void)q; return parked_q; }
static void qs_publish(void) {}
static uint64_t qs_commit(qs *q, uint64_t f, int whole) { (void)q; return whole ? f : 0; }
static uint64_t vka_done(void) { return 0; }
static uint64_t vka_fence_queued(void) { return 0; }
static uint64_t vka_rp_sub_commit_sig(uint64_t f, uint64_t sig) { commits++; last_reserved=f; last_signal=sig; return sig; }
static void vka_rp_queue_activate(uint64_t x) {(void)x;}
static void vka_rp_set_queue_origin(int x) {(void)x;}
static void vka_gp_sub_frame(uint64_t x) {(void)x;}
static void vka_exec_sub_frame(uint64_t x) {(void)x;}
static void vka_rp_sub_cont(int x) {(void)x;}
static void vka_rp_sub_begin(uint64_t x) {(void)x;begins++;}
static int vka_rp_exec_pk(const uint8_t *h, uint64_t f, int *c) {(void)f;(void)c;return h != 0;}
static int vka_rp_resume(const int *c, uint64_t f, int *out) {(void)c;(void)f;(void)out;return 0;}
int vka_rp_join_allowed(void) { return !effects; }
int vka_rp_sub_join(uint64_t a, uint64_t b, uint64_t c, int d, uint64_t e) {(void)a;(void)b;(void)c;(void)d;(void)e;joins++;return 1;}
'''
POST = r'''
static int run(uint64_t fence, uint64_t frame, int park) {
    const uint8_t *h[1] = {park ? (const uint8_t *)1 : 0};
    qs_sub s = {.serial=1,.fence=fence,.frame=frame,.nh=1,.h=h};
    return qs_run_cb(0,&s);
}
int main(void) {
    mode=0; assert(!run(1,1,0)); assert(commits==1 && !g_bt.open && joins==0 && last_signal==1);
    mode=3; assert(!run(2,2,0)); assert(g_bt.open && commits==1);
    assert(!run(3,2,0)); assert(joins==1 && g_bt.n==2 && commits==1);
    assert(!run(4,2,0)); assert(joins==2 && g_bt.n==3 && commits==1);
    assert(!run(5,2,0)); assert(commits==2 && last_signal==4 && g_bt.n==1);
    atomic_store(&g_cpu_nwait,1); atomic_store(&g_cpu_want,5); assert(bt_wanted()); bt_flush(1);
    assert(commits==3 && last_reserved==5 && last_signal==5 && !g_bt.open);
    atomic_store(&g_cpu_nwait,0); assert(!run(6,3,0)); assert(g_bt.open);
    assert(!run(7,4,0)); assert(commits==4 && last_signal==6 && g_bt.n==1);
    assert(run(8,4,1)); assert(!g_bt.open && commits==5 && last_reserved==8 && last_signal==7);
    parked_q=1; assert(!run(9,4,0)); assert(!g_bt.open && last_signal==9);
    parked_q=0; effects=1; assert(!run(10,5,0)); assert(!g_bt.open && last_signal==10);
    effects=0; mode=0; assert(!run(10,5,0)); assert(!g_bt.open && last_signal==10);
    puts("joined worker decisions: ok");
    return 0;
}
'''


class JoinedSubmissions(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
    def test_worker_batch_and_fence_decisions(self):
        source = WORKER.read_text()
        block = source[source.index('// ---------- Joined submissions'):source.index('// A wait for an event the CPU sets:')]
        # Prototype has external linkage, matching the stub definition above.
        with tempfile.TemporaryDirectory() as d:
            c, exe = Path(d, 'test.c'), Path(d, 'test')
            c.write_text(PRE + block + POST)
            build = subprocess.run(['cc', '-std=gnu11', '-O1', '-g', '-Wall', '-Werror', '-Wno-unused-function', '-Wno-unused-variable', str(c), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)

    def test_part_effects_are_excluded(self):
        source = EXEC.read_text()
        block = source[source.index('int vka_rp_join_allowed('):source.index('uint64_t vka_rp_sub_commit(', source.index('int vka_rp_join_allowed('))]
        self.assertIn('VKA_ENV("DM_VK_PART_EFFECTS", DM_GAME_PART_EFFECTS)', block)


if __name__ == '__main__':
    unittest.main()
