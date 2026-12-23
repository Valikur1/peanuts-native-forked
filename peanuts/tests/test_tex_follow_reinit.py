"""PR 3689 adapted to the fork's linear texture-follow list and serial index.

Compiles the actual list and NVN initialize/finalize code with host stand-ins for
Vulkan. Checks both the default-off path and the opt-in path independently.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'dm/gfx/nvn/hle_nvn.c'

PRELUDE = r'''
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "nvn_obj.h"
#include "nvn_hmap.h"
#include "../vk_android/vka_texown.h"
#define LOG(...) ((void)0)
#define OLOG(...) ((void)0)
#define die(...) abort()
#define NVN(name, ret, ...) ret name(__VA_ARGS__)
#define TX(t) ((tex_t *)(t))
static int dirty_on, flush_on, follow_on = 1, dirty_result;
#define DM_GAME_TEX_FLUSH_UPLOAD flush_on
#define DM_GAME_TEX_DIRTY_UPLOAD dirty_on
int nvn_tex_follow(void) { return follow_on; }
static uint64_t nvn_dirty_now(void) { return 1; }
static void nvn_dirty_protect(const void *p, uint64_t n) { (void)p; (void)n; }
static const void *nvn_dirty_span(const void *p, uint64_t n) { (void)n; return p; }
static int nvn_dirty_since_span(const void *s, const void *p, uint64_t n, uint64_t t) { (void)s; (void)p; (void)n; (void)t; return dirty_result; }
uint64_t nvn_new_serial(void) { static uint64_t n; return ++n; }
static int marked, ended, kept;
void mtl_tex_cpu_written(const tex_t *t) { (void)t; marked++; }
void mtl_tex_flushed(const tex_t *t) { (void)t; marked++; }
int mtl_tex_gpu_owned(uint64_t s) { (void)s; return 0; }
static nvn_hmap own;
static int holds(uintptr_t o, uint64_t s) { const tex_t *t = (const tex_t *)o; return t->magic == MAGIC('T','E','X',0) && t->serial == s; }
void mtl_tex_init(const tex_t *t) { vto_own(&own, t->serial, t); }
int mtl_tex_release(tex_t *t) { int r = vto_release(&own, t->serial, t, holds); if (r) ended++; else kept++; return r; }
static void nvn_gl_tex_release(uint64_t s) { (void)s; }
static void nvn_gl_tex_bind(uint64_t s, uint32_t n) { (void)s; (void)n; }
static void pc_use(const pool_t *p, int k, int64_t o, uint64_t n) { (void)p; (void)k; (void)o; (void)n; }
enum { SHK_TEX };
static int g_shp_place;
static int shp_use(int k, uint64_t a, uint64_t n, void *x, void *y) { (void)k; (void)a; (void)n; (void)x; (void)y; return 0; }
static void mtl_pool_place(const void *p, uint64_t n, const char *why) { (void)p; (void)n; (void)why; }
static void mtl_pool_need(const void *p, uint64_t n, const char *why) { (void)p; (void)n; (void)why; }
'''

MAIN = r'''
static int bad;
#define CHECK(c, ...) do { if (!(c)) { bad = 1; printf(__VA_ARGS__); printf("\n"); } } while (0)
static size_t listed(void) { uint64_t r, m; nvn_ft_stats(&r, &m); return (size_t)r; }
static void check_index(void) {
    if (!ft_fix_on()) return;
    CHECK(g_ftix.n == g_nft, "index count %u vs %zu", g_ftix.n, g_nft);
    for (size_t i = 0; i < g_nft; i++) {
        uintptr_t pos = (uintptr_t)nvn_hm_get(&g_ftix, &g_ft[i].t.serial);
        CHECK(pos == i + 1, "serial index mismatch %zu vs %zu", (size_t)pos, i + 1);
    }
}
static void *worker(void *arg) {
    uintptr_t id = (uintptr_t)arg;
    pool_t p = {.magic = MAGIC('P','O','O','L')};
    uint8_t mem[16] = {0};
    for (int i = 0; i < 5000; i++) {
        tex_t t = {.serial = 1000000000ull + id * 10000 + i, .pool = &p, .mem = mem};
        t.L.size = sizeof mem; t.d.target = NVN_TEXTURE_TARGET_2D;
        ft_add(&t); ft_del(t.serial);
    }
    return NULL;
}
int main(void) {
    int enabled = ft_fix_on();
    pool_t pool = {.magic = MAGIC('P','O','O','L'), .mem = calloc(1, 128 << 20), .size = 128 << 20};
    static NVNtexture t[300], copy;
    tex_builder_t b = {.d = {.target = NVN_TEXTURE_TARGET_2D, .format = NVN_FORMAT_RGBA8, .width = 256, .height = 256, .depth = 1, .levels = 1}, .pool = &pool};
    for (int i = 0; i < 300; i++) { b.off = (int64_t)(i % 100) << 18; nvnTextureInitialize(&t[i], (NVNtextureBuilder *)&b); }
    CHECK(listed() == 300, "initial list %zu", listed()); check_index();
    for (int n = 0; n < 50; n++) for (int i = 0; i < 40; i++) { b.off = (int64_t)((i + n) % 100) << 18; nvnTextureInitialize(&t[i], (NVNtextureBuilder *)&b); }
    CHECK(listed() == (enabled ? 300u : 2300u), "reinit list %zu", listed());
    CHECK(ended == 2000, "ended %d", ended); check_index();
    ft_flush(pool.mem, pool.size);
    CHECK(marked == (enabled ? 300 : 2300) && listed() == 0, "flush marked %d list %zu", marked, listed()); check_index();
    b.off = 0; nvnTextureInitialize(&t[0], (NVNtextureBuilder *)&b);
    copy = t[0]; nvnTextureFinalize(&copy);
    CHECK(listed() == (enabled ? 1u : 0u), "copy finalize list %zu", listed());
    CHECK(kept == 1, "copy kept %d", kept); check_index();
    if (enabled) {
        copy = t[0]; b.off = 1 << 20; nvnTextureInitialize(&copy, (NVNtextureBuilder *)&b);
        CHECK(listed() == 2 && nvn_ft_tracked(TX(&t[0])->serial), "copy reinit list %zu", listed()); check_index();
        nvnTextureFinalize(&copy); nvnTextureFinalize(&t[0]);
        CHECK(listed() == 0, "finalize list %zu", listed()); check_index();
        // Remove entries from both ends and the middle by partial flush and by dirty tracking.
        for (int i = 0; i < 300; i++) { b.off = (int64_t)i << 18; nvnTextureInitialize(&t[i], (NVNtextureBuilder *)&b); }
        ft_flush(pool.mem + (50 << 18), 100 << 18); check_index();
        dirty_on = 1; dirty_result = 1;
        CHECK(nvn_ft_written(TX(&t[0])) == 1, "dirty entry not removed"); check_index();
        nvn_ft_poll(); check_index();
        dirty_on = 0;
        for (int i = 0; i < 300; i++) nvnTextureFinalize(&t[i]);
        CHECK(listed() == 0, "after partial flush and finalizes %zu", listed()); check_index();
        pthread_t th[6];
        for (uintptr_t i = 0; i < 6; i++) CHECK(!pthread_create(&th[i], NULL, worker, (void *)i), "pthread create");
        for (int i = 0; i < 6; i++) pthread_join(th[i], NULL);
        CHECK(listed() == 0, "threaded list %zu", listed()); check_index();
    }
    free(pool.mem); free(g_ft); free(g_ftix.keys); free(g_ftix.vals); free(own.keys); free(own.vals);
    puts(bad ? "FAIL" : "ok"); return bad;
}
'''


@unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
class FollowReinit(unittest.TestCase):
    def test_list_and_ownership(self):
        src = SOURCE.read_text(encoding='utf-8')
        listing = src[src.index('static int tfu_key(void)'):src.index('// Flushed ranges (every game):')]
        lifecycle = src[src.index('__attribute__((weak)) int dm_codec_is_video_mem'):src.index('NVN(nvnTextureGetFlags,')]
        with tempfile.TemporaryDirectory(prefix='tex_follow_') as d:
            c, exe = Path(d, 'test.c'), Path(d, 'test')
            c.write_text(PRELUDE + listing + lifecycle + MAIN, encoding='utf-8')
            r = subprocess.run(['cc', '-std=gnu11', '-O1', '-g', '-Wall', '-Werror', '-Wno-unused-function', '-fsanitize=address,undefined',
                                '-fno-sanitize-recover=all', '-I', str(ROOT / 'dm/gfx/nvn'), '-I', str(ROOT / 'dm/gfx/nvn/include'),
                                '-o', str(exe), str(c), str(ROOT / 'dm/gfx/nvn/nvn_tex.c'), '-lpthread'], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-6000:])
            for value in ('0', '1'):
                with self.subTest(enabled=value):
                    env = dict(os.environ, DM_VK_TEX_FOLLOW_REINIT=value, ASAN_OPTIONS='detect_leaks=0')
                    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120, env=env)
                    self.assertEqual((r.returncode, r.stdout.strip()), (0, 'ok'), r.stdout + r.stderr[-6000:])


if __name__ == '__main__':
    unittest.main()
