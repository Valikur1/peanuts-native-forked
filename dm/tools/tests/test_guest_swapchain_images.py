"""Guest Vulkan swap_window uses Android's image count without exposing it to the guest.

Compile the real GSwap, swap_drop_real and swap_window with stand-in WSI calls. No Vulkan
loader, Android window or GPU driver is involved; device testing is still necessary.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / 'dm/gfx/vk_android/vka_guest.c'

HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "vulkan/vulkan_core.h"
#define FP_IN ((void)0)
#define FP_OUT ((void)0)
#define VLOG(...) ((void)0)
#define VRED(...) ((void)0)

STRUCTS
static int crop_applied, last_physical = 1, can_begin = 1, available = 1;
static int creates, destroys, ends, sems, waits, fail_create, fail_sem_at;
static uint32_t driver_images, surface_min, asked_min;
static int surf_window(GSurf *s) { (void)s; return available; }
static void *vka_guest_begin_wsi(uint64_t epoch) { (void)epoch; return can_begin ? (void *)1 : NULL; }
static void vka_guest_end_wsi(void) { ends++; }
static VkResult real_vkGetPhysicalDeviceSurfaceCapabilitiesKHR(int p, VkSurfaceKHR s, VkSurfaceCapabilitiesKHR *c) {
    (void)p; (void)s; memset(c, 0, sizeof *c); c->minImageCount = surface_min;
    c->supportedTransforms = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR; c->currentTransform = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR;
    c->supportedCompositeAlpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR; c->supportedUsageFlags = VK_IMAGE_USAGE_TRANSFER_DST_BIT;
    return VK_SUCCESS;
}
static VkResult real_vkCreateSwapchainKHR(VkDevice d, const VkSwapchainCreateInfoKHR *ci, const VkAllocationCallbacks *a, VkSwapchainKHR *s) {
    (void)d; (void)a; creates++; asked_min = ci->minImageCount; assert(ci->imageUsage & VK_IMAGE_USAGE_TRANSFER_DST_BIT);
    if (fail_create) return VK_ERROR_INITIALIZATION_FAILED;
    *s = (VkSwapchainKHR)(uintptr_t)1; return VK_SUCCESS;
}
static VkResult real_vkGetSwapchainImagesKHR(VkDevice d, VkSwapchainKHR s, uint32_t *n, VkImage *out) {
    (void)d; (void)s; if (!out) { *n = driver_images; return VK_SUCCESS; }
    assert(*n == driver_images); for (uint32_t i = 0; i < *n; i++) out[i] = (VkImage)(uintptr_t)(i + 1); return VK_SUCCESS;
}
static void real_vkDestroySwapchainKHR(VkDevice d, VkSwapchainKHR s, const VkAllocationCallbacks *a) { (void)d; (void)s; (void)a; destroys++; }
static VkResult px_vkCreateSemaphore(VkDevice d, const VkSemaphoreCreateInfo *c, const VkAllocationCallbacks *a, VkSemaphore *s) {
    (void)d; (void)c; (void)a; sems++; if (fail_sem_at == sems) return VK_ERROR_OUT_OF_HOST_MEMORY;
    *s = (VkSemaphore)(uintptr_t)sems; return VK_SUCCESS;
}
static VkResult fpreal_vkWaitForFences(VkDevice d, uint32_t n, const VkFence *f, VkBool32 all, uint64_t t) {
    (void)d; (void)n; (void)f; (void)all; (void)t; waits++; return VK_SUCCESS;
}

FUNCTIONS

static GSwap make_swap(GSurf *g, uint32_t guest) {
    GSwap s = {0}; s.surf = g; s.n = guest; s.ci.minImageCount = guest;
    s.ci.preTransform = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR; s.ci.compositeAlpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR;
    return s;
}
static void reset(void) { creates = destroys = ends = sems = waits = fail_create = fail_sem_at = 0; available = can_begin = 1; surface_min = 3; }
int main(void) {
    GSurf g = {.epoch = 1}; GSwap s;
    reset(); driver_images = 4; s = make_swap(&g, 3);
    assert(swap_window(&s) && creates == 1 && asked_min == 3 && s.n == 3 && s.nreal == 4 && sems == 8 && ends == 1);
    assert(s.img[3] && s.copied[3] && s.acq[3]);
    assert(swap_window(&s) && creates == 1); /* same window: no rebuild */
    s.busy[1] = 1; g.epoch++; assert(swap_window(&s) && creates == 2 && destroys == 1 && waits == 1 && sems == 8);
    swap_drop_real(&s); assert(destroys == 2);

    reset(); g.epoch = 1; driver_images = 16; surface_min = 4; s = make_swap(&g, 8);
    assert(swap_window(&s) && asked_min == 8 && s.n == 8 && s.nreal == 16 && sems == 32 && s.img[15]); swap_drop_real(&s);
    reset(); driver_images = 4; surface_min = 4; s = make_swap(&g, 3);
    assert(swap_window(&s) && asked_min == 4 && s.n == 3 && s.nreal == 4); swap_drop_real(&s);
    reset(); driver_images = 17; s = make_swap(&g, 3);
    assert(!swap_window(&s) && creates == 1 && destroys == 1 && !s.real && !s.nreal && sems == 0 && ends == 1);
    reset(); driver_images = 0; s = make_swap(&g, 3);
    assert(!swap_window(&s) && destroys == 1 && !s.real && ends == 1);
    reset(); driver_images = 4; fail_create = 1; s = make_swap(&g, 3);
    assert(!swap_window(&s) && creates == 1 && destroys == 0 && ends == 1);
    reset(); driver_images = 4; fail_sem_at = 3; s = make_swap(&g, 3);
    assert(!swap_window(&s) && destroys == 1 && !s.real && !s.nreal && ends == 1);
    fail_sem_at = 0; assert(swap_window(&s) && creates == 2 && s.nreal == 4); swap_drop_real(&s);
    reset(); driver_images = 4; can_begin = 0; s = make_swap(&g, 3);
    assert(!swap_window(&s) && creates == 0 && ends == 0);
    reset(); available = 0; s = make_swap(&g, 3);
    assert(!swap_window(&s) && creates == 0 && ends == 0);
    return 0;
}
'''


def definition(src, start):
    at = src.index(start)
    return src[at:src.index('\n}\n', at) + 3]


@unittest.skipUnless(shutil.which('cc'), 'C compiler required')
class GuestSwapchainImages(unittest.TestCase):
    def test_guest_indices_remain_separate(self):
        src = SRC.read_text(encoding='utf-8')
        acquire = definition(src, 'static VkResult guest_vkAcquireNextImageKHR(')
        present = definition(src, 'static VkResult guest_vkQueuePresentKHR(')
        free = definition(src, 'static void swap_free(')
        self.assertIn('s->turn++ % s->n', acquire)
        self.assertIn('s->real_of[i] = j;', acquire)
        self.assertIn('j = s->real_of[i]', present)
        self.assertIn('s->copied[j]', present)
        self.assertIn('k < RMAX', present)
        self.assertIn('i < RMAX', free)
        self.assertIn('i < s->n', free)

    def test_real_swap_window_with_fake_wsi(self):
        src = SRC.read_text(encoding='utf-8')
        structs = src[src.index('enum { GMAX = 8,'):src.index('static GSurf *surfaces;')]
        functions = definition(src, 'static void swap_drop_real(') + definition(src, 'static int swap_window(')
        code = HARNESS.replace('STRUCTS\n', structs).replace('FUNCTIONS\n', functions)
        with tempfile.TemporaryDirectory() as tmp:
            c, exe = Path(tmp) / 'guest.c', Path(tmp) / 'guest'
            c.write_text(code, encoding='utf-8')
            subprocess.run(['cc', '-std=gnu11', '-O1', '-I', str(ROOT / 'dm/third_party/vulkan-headers/include'),
                            str(c), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True, timeout=10)


if __name__ == '__main__':
    unittest.main()
