"""Exercise the actual texture-scan frame scheduler without an Android device."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]


class TextureStatsInterval(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'C compiler required')
    def test_scan_schedule(self):
        source = (ROOT / 'dm/gfx/vk_android/vka_nanscan.c').read_text()
        function = source[source.index('int vka_texstats_probe(uint64_t fs) {'):
                          source.index('int vka_texstats_room(void) {')]
        pre = r'''
#include <assert.h>
#include <stdint.h>
#include <stdatomic.h>
#include <string.h>
enum { NKEY = 8 };
static uint64_t g_ts_keys[NKEY], g_ts_last[NKEY], frame;
static int g_ts_n, enabled = 1, encoder, every = 1, draws = 1, limit = 200;
static _Atomic int g_ts_lines;
static int vka_texstats_on(void) { return enabled; }
static int vka_enc_on(void) { return encoder; }
static uint64_t vka_frame(void) { return frame; }
static int value(const char *name, int fallback) {
    if (!strcmp(name, "DM_VK_TEX_STATS_EVERY")) return every;
    if (!strcmp(name, "DM_VK_TEX_STATS_DRAWS")) return draws;
    if (!strcmp(name, "DM_VK_TEX_STATS_LINES")) return limit;
    return fallback;
}
#define VKA_ENV(name, fallback) value(name, fallback)
'''
        post = r'''
int main(void) {
    g_ts_n = 2; g_ts_keys[0] = 0x11; g_ts_keys[1] = 0x22;
    for (int i = 0; i < NKEY; i++) g_ts_last[i] = UINT64_MAX;
    frame = 100; assert(vka_texstats_probe(0x11)); assert(!vka_texstats_probe(0x11));
    frame = 101; assert(vka_texstats_probe(0x11)); // default: each frame
    every = 150; frame = 102; assert(!vka_texstats_probe(0x11));
    frame = 250; assert(!vka_texstats_probe(0x11));
    frame = 251; assert(vka_texstats_probe(0x11)); assert(!vka_texstats_probe(0x11));
    assert(vka_texstats_probe(0x22)); // independent shader schedules
    draws = 2; assert(vka_texstats_probe(0x11)); assert(!vka_texstats_probe(0x11));
    frame = 400; assert(!vka_texstats_probe(0x11));
    frame = 401; assert(vka_texstats_probe(0x11)); assert(vka_texstats_probe(0x11));
    assert(!vka_texstats_probe(0x11));
    frame = 402; enabled = 0; assert(!vka_texstats_probe(0x11)); enabled = 1;
    encoder = 1; assert(!vka_texstats_probe(0x11)); encoder = 0;
    atomic_store(&g_ts_lines, limit); assert(!vka_texstats_probe(0x11));
    atomic_store(&g_ts_lines, 0); every = 0; assert(vka_texstats_probe(0x11));
    assert(!vka_texstats_probe(0x33));
    g_ts_last[0] = UINT64_MAX; frame = 403; every = 150; assert(vka_texstats_probe(0x11));
    frame = 10; assert(vka_texstats_probe(0x11)); // frame counter reset
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            c, exe = Path(tmp) / 'test.c', Path(tmp) / 'test'
            c.write_text(pre + function + post)
            build = subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                                    str(c), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(build.returncode, 0, build.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
