"""Run the production quad-emission block with mock Vulkan and scratch storage."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]

HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "vka_draw_range.h"
typedef uintptr_t VkBuffer;
typedef uint64_t VkDeviceSize;
typedef struct { VkBuffer buf; VkDeviceSize off; void *ptr; } vka_span;
typedef struct { int count, first; } Draw;
typedef struct { int count, itype, base_vertex; uint64_t ibuf; } Indexed;
#define VK_NULL_HANDLE 0
#define VK_INDEX_TYPE_UINT32 1
#define VLOG(...) ((void)0)
#define SKIP(...) return
static int g_quad_share, vka_scr_up, g_cb, scratch_calls;
static uint32_t *allocated[100];
static unsigned alloc_count;
static VkBuffer bound;
static VkDeviceSize bound_offset;
static int32_t result[64];
static unsigned result_count;
static void ib_bind(VkBuffer b, VkDeviceSize o, VkDeviceSize n, int type) {
    (void)n; (void)type; bound = b; bound_offset = o;
}
static void draw_indexed(int cb, unsigned n, unsigned inst, unsigned first, int base, unsigned binst) {
    (void)cb; (void)inst; (void)first; (void)binst;
    assert(n <= 64); result_count = n;
    uint32_t *idx = (uint32_t *)(bound + bound_offset);
    for (unsigned i = 0; i < n; i++) result[i] = (int32_t)(idx[i] + (uint32_t)base);
}
static struct { void (*vkCmdDrawIndexed)(int, unsigned, unsigned, unsigned, int, unsigned); } vk = {draw_indexed};
static uint32_t *read_indices(uint64_t addr, int itype, uint32_t count) {
    (void)itype; uint32_t *p = malloc((size_t)count * 4); assert(p);
    memcpy(p, (void *)(uintptr_t)addr, (size_t)count * 4); return p;
}
static int vka_scratch(VkDeviceSize n, unsigned align, vka_span *s) {
    (void)align; assert(alloc_count < 100); s->ptr = malloc(n); assert(s->ptr);
    allocated[alloc_count++] = s->ptr; s->buf = (uintptr_t)s->ptr; s->off = 0; scratch_calls++; return 1;
}
static VkBuffer quad_ib(uint32_t quads) {
    static uint32_t data[60]; if (quads > 10) return 0;
    vkdi_quad_fill(data, 0, 10); return (uintptr_t)data;
}
@CACHE@
static void emit(Draw *dw, Indexed *di, int expand) {
    unsigned inst = 1, binst = 0;
@EMIT@
}
static void expect(const int32_t *want, unsigned n) {
    assert(result_count == n); for (unsigned i=0; i<n; i++) assert(result[i] == want[i]);
}
int main(void) {
    Draw d = {8, 5}; const int32_t want[] = {5,6,7,5,7,8,9,10,11,9,11,12};
    g_quad_share=0; emit(&d,NULL,1); expect(want,12); assert(scratch_calls==1);
    g_quad_share=1; emit(&d,NULL,1); expect(want,12); assert(scratch_calls==1);
    uint32_t src[] = {8,2,4,9, 3,0,2,5}; Indexed di={8,2,7,(uintptr_t)src};
    const int32_t want2[]={15,9,11,15,11,16, 10,7,9,10,9,12};
    emit(NULL,&di,1); expect(want2,12); assert(scratch_calls==2);
    emit(NULL,&di,1); expect(want2,12); assert(scratch_calls==2);
    di.base_vertex=-2; const int32_t want3[]={6,0,2,6,2,7, 1,-2,0,1,0,3};
    emit(NULL,&di,1); expect(want3,12); assert(scratch_calls==2);
    qm_reset(); emit(NULL,&di,1); expect(want3,12); assert(scratch_calls==3);
    vka_scr_up=1; emit(NULL,&di,1); expect(want3,12); assert(scratch_calls==4);
    vka_scr_up=0; g_quad_share=0; emit(NULL,&di,1); expect(want3,12); assert(scratch_calls==5);
    g_quad_share=1; d.count=4; const int32_t loop[]={5,6,7,8,5}; emit(&d,NULL,2); expect(loop,5); assert(scratch_calls==6);
    qm_reset(); for (unsigned i=0;i<alloc_count;i++) free(allocated[i]); puts("quad share emission: ok");
}
'''


class QuadShare(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'requires C compiler')
    def test_production_emission(self):
        text = (ROOT / 'dm/gfx/vk_android/vka_draw.c').read_text()
        cache = text.split('#define QM_N 4096u', 1)[1].split('static void inst_reset(void);', 1)[0]
        cache = '#define QM_N 4096u\n' + cache
        emission = text.split('    } else if (expand) {   // quads or a line loop:', 1)[1]
        emission = emission.split('\n', 1)[1].split('    } else if (dw) {', 1)[0]
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / 'test.c').write_text(HARNESS.replace('@CACHE@', cache).replace('@EMIT@', emission))
            binary = path / 'test'
            subprocess.run(['cc', '-std=gnu11', '-O1', '-g', '-Wall', '-Werror',
                            '-fsanitize=address,undefined', '-I', str(ROOT / 'dm/gfx/vk_android'),
                            str(path / 'test.c'), '-o', str(binary)], check=True)
            subprocess.run([str(binary)], check=True, env=dict(os.environ, ASAN_OPTIONS='detect_leaks=1'))


if __name__ == '__main__':
    unittest.main()
