# Spiritfarer

> Fork v3.1: experimental and not device-tested. This profile targets update
> **1.14 (v917504)** only. Upstream tested a newer runtime, not this fork.

The profile is adapted from the [upstream Spiritfarer kit](https://github.com/igawa6/peanuts-kits/tree/1fd92f93ee6c35fcc69529460bf0c4b0427a08fd/kits/0100BD400DC52000).
It uses the game's 39-bit address space; upstream found the initial loading screen
could hang without it. Upstream reports 60 fps on a Retroid Pocket G2 with both
Turnip and Qualcomm drivers. That is not a result for this fork or the Odin 2.

No gameplay, on-device Prepare, system-driver or Turnip test was performed for
this fork. Compatibility of its older packer and runtime remains to be verified.
