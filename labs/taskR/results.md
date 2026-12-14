# Task R: console on the Panasonic plasma TV (2026-12-13)

**TV.** Panasonic Viera plasma. EDID: manufacturer MEI, name `PanasonicTV0`, preferred and native
mode 1920x1080@60. It also lists 1080i, 1080p24, 720p, 480p, 480i and 640x480. Range limits:
23-61 Hz, max 150 MHz. Read with `edid-decode /sys/class/drm/card1-HDMI-A-1/edid`.

**The console was already at native 1080p** (nvidia-drm modeset and fbdev are on by default with
driver 580). The plan's resolution fix wasn't needed. The problems were tiny text (8x16 font =
240x67 characters) and the TV cropping the edges.

**Measuring the crop.** We drew nested rings of digits on tty1, then read `/dev/vcs1` to confirm the
buffer was correct. Mike sent photos.
- Before a TV factory reset: about 9 rows cut top and bottom, 10+ columns each side. The TV was
  zooming.
- After the factory reset: 2 rows top, 1 bottom, about 5 columns (40 px) each side, which is normal
  overscan. The picture-format menu has no overscan-off setting.
- With Terminus 16x32: 1 row cut at the top, 0 at the bottom, 3 columns (48 px) each side.

**What didn't work.** `video=HDMI-A-1:1360x768@60` was ignored: nvidia-drm only uses EDID modes.
The connector has no underscan or margin property (`modetest -c`: EDID, DPMS, link-status,
non-desktop, TILE, Colorspace, HDR_OUTPUT_METADATA, vrr_capable). So overscan can't be compensated
from the PC side on the console.

**Final settings.**
- `/etc/default/console-setup`: CODESET Lat15, FONTFACE Terminus, FONTSIZE 16x32, giving 120x33
  characters.
- `/etc/default/grub`: GRUB_GFXMODE=1920x1080,auto and GRUB_GFXPAYLOAD_LINUX=keep. No video=
  parameter.
- Backups: `/etc/default/grub.before-taskR` and `/etc/default/console-setup.before-taskR`.

**Gate.** Sharp: yes. No cut edges: not reachable. 1 row and 3 columns per side are lost to the TV's
fixed overscan, which Mike accepted (2026-12-13). Cold-boot check: see below.

**Cold boot (2026-12-13).**
- The font first switched from small to big partway through boot. Adding `fbcon=font:TER16x32`
  (Ubuntu's kernel has `CONFIG_FONT_TER16x32=y`) to GRUB_CMDLINE_LINUX_DEFAULT makes it big from
  the first line.
- The login prompt was cut at the left edge ("ntu 26.04.1", "-lab login:"). `/etc/issue` now
  starts with a blank line and indents by 4 spaces, and it ends with 4 spaces, so agetty's prompt is
  indented too. Backup: `/etc/issue.before-taskR`. Only the local console uses this file.
- Shell output after login still starts at column 0, so the first 3 characters of a line can fall
  in the overscan. Accepted, since SSH and the web chat are the normal ways in.
- llm-tuning.service came back after reboot (governor `performance`).
- **Gate passed:** the boot menu and the console are sharp, and the login is fully readable after a
  cold boot.
