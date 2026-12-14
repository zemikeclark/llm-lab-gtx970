#!/usr/bin/env bash
# Phase 5a: packages for the llama.cpp Vulkan build. libnvidia-gl-580 is NVIDIA's Vulkan driver;
# the headless driver package does not include it. Held with the rest of driver 580.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
export DEBIAN_FRONTEND=noninteractive
# libegl1: the NVIDIA Vulkan driver loads libEGL.so.1 and gives up without it (only a Recommends).
apt-get install -y --no-install-recommends libvulkan-dev glslc vulkan-tools libnvidia-gl-580 libegl1 spirv-headers
apt-mark hold libnvidia-gl-580 libnvidia-common-580
vulkaninfo --summary | grep -E 'deviceName|driverVersion|apiVersion'
