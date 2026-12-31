# Fork v3.5: guest Vulkan presentation and suspend

This release adapts upstream [#4199](https://github.com/igawa6/peanuts-native/pull/4199) and [#3987](https://github.com/igawa6/peanuts-native/pull/3987) on top of v3.4.

* Guest Vulkan keeps the Android swapchain images the driver provides instead of remaking the swapchain to trim its count. The guest still receives only its own requested images, in turn; Android-side images have a separate limit of 16. This targets Kingdom Hearts II's 30/60 fps oscillation on the AYN Thor. Upstream's same-scene Turnip trace found a 33.3 to 16.7 ms median frame time, not a measurement of this fork. It can use more image memory and may add presentation latency.
* On Android's Vulkan replay, suspension saves the pipeline cache, drains presents, submissions and the queue, and only then pauses pipeline workers. This avoids a modeled deadlock when replay needs a queued or gate-blocked pipeline, and stops a queued submission from undoing the pause. It is a stability fix, not a claimed fps improvement.

Neither change has been tested on a phone in this fork. In particular check guest Vulkan games on Turnip and Qualcomm drivers (including Home and back), Android 15+, and pause/resume during first-time shader compilation. The suspend regression uses modeled host threads, not a Vulkan driver. v3.4 remains the fallback.
