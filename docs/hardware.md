# Hardware inventory (Phase 0, 2026-12-13)

| Item | Value |
|---|---|
| PC | HP 810-230qe, board 2AF3, BIOS 80.21 (2014-05-29), UEFI |
| CPU | i7-4770K, 4 cores / 8 threads, AVX2, FMA, F16C |
| RAM | 2 x 8 GB DDR3-1600 (DIMM1, DIMM3). DIMM2 and DIMM4 empty. Maximum 32 GB |
| RAM bandwidth | 25.6 GB/s theoretical, dual channel confirmed. Measured 22.7 GB/s read (Phase 3, `labs/phase3/results.md`) |
| GPU | EVGA GTX 970 (GM204, 10de:13c2), PCIe Gen3 x16, confirmed under load (Phase 7X) |
| SSD | sda, Crucial MX100 256 GB SATA. Model disk: ext4 at /srv/models (wiped 2026-12-13) |
| HDD | sdb, Seagate 2 TB. Ubuntu is here: 100 GB root LV, rest of the VG is free |
| Ethernet | eno1, Realtek RTL8111 (r8169) |
| Wi-Fi | Broadcom BCM43142 (14e4:4365), 802.11b/g/n, no driver loaded |
| Display | HDMI-A-1 |
| OS | Ubuntu Server 26.04.1, kernel 7.0.0-48-generic |
| Secure Boot | Enabled. Works with the signed NVIDIA modules |
