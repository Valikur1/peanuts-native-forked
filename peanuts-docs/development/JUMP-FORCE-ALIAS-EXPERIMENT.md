# Jump Force: experimental linear texture alias sync

This is an **unverified hypothesis**, not a fix. Jump Force has dark characters and stages in reported New York scenes. The available logs do not establish that the game uses the compatible linear texture aliases handled here. In particular, the virtual-pool alias warning in those logs is a different mechanism and is not evidence of this one.

The renderer-only code is adapted from [peanuts-native PR #717](https://github.com/igawa6/peanuts-native/pull/717), head `1773e43f13dbb2a8e8601aedbc0684d2d2d53e7e`. Upstream's reported shading test was on Mario + Rabbids Sparks of Hope, not Jump Force. The PR is conflicting with its upstream base. This checkout differs from Peanuts Forked v2.7 (`4c99eb82e7273b929421b70c35b78de11495bb06`), including in the render-pass code. This experiment is on the current checkout, **not** an exact v2.7 build.

The upstream profile machinery is intentionally not ported. `DM_VK_ALIAS_SYNC` defaults to `0`; `DM_VK_ALIAS_SYNC=1` opts into the experiment in a build containing this patch. Compatible GPU-written, linear, single-level 2D images with the same storage and matching byte layout can be copied to different-shaped live aliases. Block-compressed, sparse, scaled, virtual-pool and other incompatible images are excluded. Matching copies and a limited number of rejected candidates are logged. The absence of a logged copy does not prove that all possible aliasing mechanisms are absent.

The patch retains the queue cancellation, image-write hook, pass-end and pass-begin flushes, pre- and post-dispatch flushes, and submission writeback flush from the PR; the draw hooks were adapted to this checkout. GPU synchronization, queue ordering and interactions with other texture mechanisms have **not** been validated on a device.

## Checks and remaining work

- The modified renderer files passed GCC host syntax checks with temporary Android header stubs. This is not an Android NDK compilation.
- A temporary host harness using the actual shape/match functions passed synthetic positive and negative cases, including differing dimensions, row stride, storage, level count, compression block size and transfer usage. It did not exercise Vulkan copies, queues, concurrency or a game.
- No APK was built: the environment did not have Java, the Android SDK/NDK, CMake or Ninja. No device test or driver coverage is claimed.
- Before any testing, build a distinctly identified side-by-side test APK with the Jump Force profile and verify its package, signature and isolation. Do not replace the existing app or its saves; ask for explicit approval before any installation and disclose package name and size. A side-by-side app has its own private data, but shared external paths and any pack/build paths must also be checked before use.
- Compare the same in-game scene with the switch off and on, retain logs, and look for `alias sync: ... copied into ...` as evidence that this specific path ran. Even if it runs, only a controlled visual comparison can establish whether it changes the symptom. Copies can affect performance and correctness, so treat regressions as possible.
