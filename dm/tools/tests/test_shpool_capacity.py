"""Exercise the shader-pool table extracted from hle_nvn.c with synthetic addresses."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[3]
PRE = '#include <assert.h>\n#include <stdint.h>\n#include <stdatomic.h>\n#include <pthread.h>\n#include <sched.h>\n#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\ntypedef struct {uint32_t flags; uint8_t *mem; uint64_t size;} pool_t;\nstatic unsigned warnings;\n#define LOG(...) do { warnings++; } while(0)\nstatic int dm_guest_unmapped(uintptr_t a,uint64_t n){(void)a;(void)n;return 0;}\nstatic void mtl_pool_need(const void *p,uint64_t n,const char *s){(void)p;(void)n;(void)s;}\n'
MAIN = 'static pool_t p[3100];\nstatic uintptr_t addr(int i) { return 0x10000000ull + (uint64_t)i * 8192; }\nstatic void *writer(void *x) { (void)x; for (int j=0;j<5000;j++) { int i=j%128; shp_del(&p[i]); shp_add(&p[i],(uint64_t)j+1); } return NULL; }\nstatic void *reader(void *x) { (void)x; for (int j=0;j<50000;j++) { int i=j%128; uint64_t lo=0,hi=0; if(shp_find(addr(i)+8,4,&lo,&hi)) assert(lo==addr(i) && hi==addr(i)+4096); } return NULL; }\nint main(void) {\n  g_shp_place=0; for (int i=0;i<3100;i++) p[i]=(pool_t){.mem=(uint8_t *)addr(i),.size=4096};\n  for (int i=3072;i>=0;i--) shp_add(&p[i],(uint64_t)i+1);\n  int n=atomic_load(&g_shp_n); assert(n == (SHP_MAX < 3073 ? SHP_MAX : 3073));\n  assert(g_shp_over == (SHP_MAX < 3073 ? 3073-SHP_MAX : 0));\n  for (int i=0;i<3073;i++) { uint64_t lo=0,hi=0; int hit=shp_find(addr(i)+8,4,&lo,&hi); assert(hit == (i >= 3073-n)); if(hit) assert(lo==addr(i) && hi==addr(i)+4096); }\n  for (int i=0;i<3073;i++) shp_del(&p[i]); assert(!atomic_load(&g_shp_n));\n  for (int i=0;i<128;i++) shp_add(&p[i],i+1);\n  pthread_t w,r[3]; assert(!pthread_create(&w,0,writer,0)); for(int i=0;i<3;i++) assert(!pthread_create(&r[i],0,reader,0));\n  pthread_join(w,0); for(int i=0;i<3;i++) pthread_join(r[i],0); assert(atomic_load(&g_shp_n)==128);\n  printf("SHP_MAX=%d, table bytes=%zu, loaded 3073: %d, overflow: %d; concurrent stress passed\\n",SHP_MAX,sizeof g_shp+sizeof g_shp_lo+sizeof g_shp_hi,n,(3073-n));\n}\n'

@unittest.skipUnless(shutil.which("cc"), "C compiler required")
class ShaderPools(unittest.TestCase):
    def test_capacity_and_concurrent_readers(self):
        src = (ROOT / "dm/gfx/nvn/hle_nvn.c").read_text()
        code = src[src.index("enum { SHP_MAX = "):src.index("static void shp_report(")]
        with tempfile.TemporaryDirectory() as td:
            c = Path(td) / "test.c"; exe = Path(td) / "test"
            c.write_text(PRE + code + MAIN)
            flags = os.environ.get("SHPOOL_CFLAGS", "").split()
            subprocess.run(["cc", "-std=gnu11", "-O1", "-pthread", *flags, str(c), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True, timeout=60)

if __name__ == "__main__": unittest.main()
