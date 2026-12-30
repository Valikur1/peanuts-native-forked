# Fork v3.4: Vulkan replay experiments

This release adapts upstream [#4190](https://github.com/igawa6/peanuts-native/pull/4190), [#3939](https://github.com/igawa6/peanuts-native/pull/3939), and [#3956](https://github.com/igawa6/peanuts-native/pull/3956).

* The compute lane uses the graphics compilation gate below its available-memory threshold instead of waiting indefinitely. This is enabled without a switch.
* `DM_VK_SUB_JOIN=32` enables experimental queue submission batching (default `0`); earlier fences complete with their batch. It is unavailable while `DM_VK_PART_EFFECTS` is enabled. Try it per game and check timing, picture and synchronization.
* `DM_VK_SCRATCH_KEEP=1` enables experimental retention of the recent scratch working set (default `0`); more memory can remain held between frames and briefly after a heavy scene.

These switches can be entered in a game's Extra environment. They have not been tested on a device in this fork. Neither is known to improve FINAL FANTASY RESONANCE; the upstream results are game and workload dependent. Do not enable them globally without device testing.
