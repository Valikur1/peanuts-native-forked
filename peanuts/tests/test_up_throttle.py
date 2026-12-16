"""Exercise the production Android upload-throttle body with a stubbed timeline."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
DEV = ROOT / 'dm/gfx/vk_android/vka_dev.c'


@unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
class UploadThrottle(unittest.TestCase):
    def test_early_return_and_waits(self):
        source = DEV.read_text()
        start = source.index('void vka_up_throttle(void) {')
        end = source.index('\nvoid vka_up_stats(', start)
        body = source[start:end]
        program = r'''
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
typedef uint64_t VkDeviceSize;
typedef struct sblk { struct sblk *next; uint64_t size, fence; int up; } sblk;
static pthread_mutex_t g_smu = PTHREAD_MUTEX_INITIALIZER;
static sblk *g_busy;
static int g_utl, queries, waits, wait_ok;
static uint64_t done, waited;
static double cap_mb;
#define VKA_ENVF(name, def) (cap_mb)
static uint64_t up_done(void) { queries++; return done; }
static int up_wait(uint64_t f) { waits++; waited = f; if (wait_ok) done = f; return wait_ok; }
''' + body + r'''
static void reset(sblk *busy, double cap) {
    g_busy = busy; cap_mb = cap; g_utl = 1; queries = waits = 0; done = waited = 0; wait_ok = 1;
}
int main(void) {
    sblk c = {0, 9, 5, 0}, b = {&c, 400000, 2, 1}, a = {&b, 648576, 1, 1};
    reset(&a, 1); vka_up_throttle(); assert(queries == 0 && waits == 0); /* exactly at cap */
    reset(&a, 1); g_utl = 0; vka_up_throttle(); assert(queries == 0 && waits == 0);
    reset(&a, 1); a.size++; vka_up_throttle(); assert(queries == 2 && waits == 1 && waited == 1);
    reset(&a, 1); done = 2; vka_up_throttle(); assert(queries == 1 && waits == 0); /* finished counted in fast sum */
    reset(&a, 1); wait_ok = 0; vka_up_throttle(); assert(queries == 1 && waits == 1 && waited == 1);
    reset(&c, 0); vka_up_throttle(); assert(queries == 0 && waits == 0); /* non-upload ignored */
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            src, exe = Path(tmp) / 'test.c', Path(tmp) / 'test'
            src.write_text(program)
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-pthread', str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True, timeout=10)
