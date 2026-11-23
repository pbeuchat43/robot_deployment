# ZED 2i design probe on Jah

On 23 November 2026 the borrowed ZED 2i delivered side-by-side 720p video at both proposed capture rates. Both GPU depth modes sustained nominal 30 Hz in short camera-only trials. The PVA profile opened successfully and delivered fewer frames. These observations informed the [integration design](../../design/2026-11-23-zed-2i.md). The [numeric summary](summary.json) includes the depth, timing, wrap and replay measurements.

## Target and capture

Jah reported Orin NX in its existing 15 W mode, L4T `39.2.1-20260806224157`, kernel `6.8.12-1021-tegra`, TensorRT `10.16.2.10-1+cuda13.2`, and `v4l2-ctl` 1.26.1. Video negotiated 5000 Mb/s through the SuperSpeed hub. The camera's separate HID sensor interface negotiated 12 Mb/s. OAK-D stayed connected, D455 was unplugged, and only the normal manager and web management services were active at preflight. The shared verification lock covered the probes.

Two sequential V4L2 MMAP captures used YUYV at 2560×720 (two 1280×720 eyes). Each dequeued 180 frames and discarded the pixels. Rate is 179 intervals divided by elapsed kernel buffer time. Percentiles describe the intervals between kernel timestamps. They do not measure physical latency. The probe restored and verified the starting format and frame rate after the second capture.

| Requested Hz | Observed Hz | Sequence gaps | Median / p95 interval, ms | Min / max interval, ms |
| --- | ---: | ---: | ---: | ---: |
| 30 | 29.999 | 0 | 33.374 / 33.392 | 33.179 / 33.569 |
| 60 | 59.998 | 0 | 16.626 / 16.754 | 16.600 / 16.774 |

The companion metadata endpoint advertised `UVCH`. During a separate 30-buffer sample, all 30 metadata buffers matched a video sequence and kernel timestamp exactly. The 3,390 payload records contained 30 distinct presentation timestamps (PTS) and 3,390 distinct source-clock readings. The device advertised a 150 MHz clock. V4L2 marked the buffer timestamps monotonic with source flag `ts-src-soe`. These facts support investigating a raw clock and capture association. They do not establish an optical exposure midpoint for either eye, per-row timing, SDK grab association or camera-to-IMU offset. [Kernel UVC metadata format](https://docs.kernel.org/userspace-api/media/v4l/metafmt-uvc.html)

A longer capture paired **1,000 of 1,000** metadata buffers to video by sequence and identical kernel timestamp over 33.301 s. There were zero sequence gaps and exactly one backward 32-bit PTS transition. Across all 999 intervals, including that transition, unsigned modulo increments ranged from 5,000,318 to 5,000,322 ticks. This is direct evidence of a counter wrap in this trace. At the advertised frequency the wrap period is approximately 28.63 s. An implementation that treats every backward PTS transition as a device reset would produce spurious generation changes.

## SDK and depth

The standard host SDK path was absent. The official [JetPack 7.2/7.2.1 SDK 5.6.0 installer](https://www.stereolabs.com/developers/release/5.6) was downloaded, hashed and extracted in the private experiment directory. A C++ probe compiled and linked against the extracted SDK. The SDK reported version 5.6.0 and one ZED 2i descriptor with a selectable serial. Running the serial-selected HD720/30 open with depth disabled returned `NOT VALID SERIAL NUMBER FOR SENSORS MODULE MCU`; the preceding SDK diagnostics explicitly reported permission denied. This is an access failure. No serial mismatch was established. The bundled rules identify USB HID product `2b03:f881` and its hidraw device. Both need runtime-account access checked on the installed configuration.

After the operator granted a per-user ACL to those two nodes, the first retry reached calibration and returned `CALIBRATION FILE NOT AVAILABLE`. Setting `ZED_DIR` to the extracted SDK, using its writable `settings` directory as an absolute path, and retrying allowed the SDK to download factory calibration and open. The unit reported video/sensor firmware 1523/777, focal length 2.136 mm (wide), baseline 119.894 mm, and nominal IMU rate 400 Hz. Effective rectified left focal length varied across opens, e.g. 523.765 to 524.491 px, supporting a per-open calibration fingerprint. The first frame of each live probe returned zero for exposure midpoint. A 180-frame depth-disabled run saw 2,378 strictly increasing IMU timestamps and two non-increasing batch entries. The provider must account for duplicate or stale entries.

At HD720/30 each depth trial grabbed 240 frames, retrieved the rectified left image and metric depth into CPU memory, and sampled depth every 32 pixels in both axes. Fill and temporal stabilization were off. The SDK reported the requested compute device at open. Each trial includes 220,800 sampled pixels in total. The table reports finite positive depth at those pixels in an unmeasured bench scene. It measures coverage, not depth accuracy. Times are host monotonic immediately after `grab()` minus the SDK `IMAGE` stamp, before output retrieval. They exclude exposure-to-host delay and downstream delivery.

| Depth mode | SDK-image Hz | Intervals >50 ms | SDK-to-grab median / p95 / p99, ms | Valid sampled depth |
| --- | ---: | ---: | ---: | ---: |
| NEURAL, GPU | 29.999 | 0 | 46.233 / 46.485 / 46.872 | 80.66% |
| NEURAL_LIGHT, GPU | 29.999 | 0 | 36.183 / 36.508 / 36.806 | 67.08% |
| NEURAL_LIGHT, PVA | 23.662 | 64 | 86.281 / 99.228 / 101.968 | 67.17% |

The first GPU opens optimized models. SDK cumulative drop counts at trial end were 1,619, 2,670 and 550 respectively. The in-window gaps and cumulative counters have different measurement boundaries. These camera-only trials support keeping NEURAL/GPU as the first qualification target and testing NEURAL_LIGHT/GPU as the lower-latency option. PVA merits a separate workload test if GPU contention justifies the trade.

With optimized models available, another 240-frame NEURAL/GPU trial at 30 Hz delivered 29.999 Hz with 46.57/46.87 ms median/p95 SDK-to-grab age. At 60 Hz native capture capped to 30 processed pairs/s it delivered 29.936 Hz with 41.07/48.00 ms median/p95. The median improved while p95 rose. A warm PVA repeat delivered 23.585 Hz with 101.08 ms p95 and 65 intervals over 50 ms. These settings have no measured physical scene-to-output latency yet.

## Associating SDK grabs with UVC metadata

While the SDK alone owned video, an adjacent reader captured kernel metadata. At 30 Hz with depth disabled, all 240 SDK `IMAGE` timestamps matched distinct metadata buffer timestamps at microsecond precision (SDK minus kernel +382 ns). At native 60 Hz with NEURAL/GPU capped at 30 Hz, all 1,080 grabs over 36.052 s matched unique buffers within the preselected ±1 µs window (−470 ns throughout this run). Every match had one raw PTS and the matched series crossed one wrap. Of 1,079 successive kernel sequence increments, 1,071 were two, seven were three and one was one. For one interval, PTS tick progression corresponded to a different number of nominal native periods than its kernel sequence increment.

The first binary metadata analysis stopped on an incomplete trailing buffer at shutdown. Reanalysis accepted only complete buffers and excluded the remaining 784 bytes. All reported SDK matches used complete buffers. Ignore empty stop buffers. Preserve raw PTS and kernel sequence independently and re-establish the clock relationship per session. Neither a one-microsecond software join nor the V4L2 source flag measures optical exposure-time uncertainty.

## Private SVO2 fixtures and ZED tracking

Two lossless recordings retain the unrectified stereo inputs and sensor data. Reopening the files with the same SDK and private calibration decoded both rectified eyes for every stored frame. The stationary clip had 120 pairs over 3.967 s. The hand-rotation clip had 720 pairs over 24.168 s, including six image intervals exceeding 50 ms. All image timestamps increased. The operator estimated a clockwise turn of approximately 30–40° followed by a return to the original heading. The pivot and endpoint were hand-held.

Both clips replayed separately through SDK GEN_3 with depth disabled, area memory off, pose smoothing off, SDK image coordinates and metre units. IMU fusion was off for VO and on for VIO. Every recorded frame had an OK pose with its exact SDK image timestamp in each run. For the turn, use component-wise median position and sign-aligned normalized median quaternion over zero-based frame windows [60,110), [350,410), [650,710). Heading is the direction of the forward axis expressed in the starting optical frame. Positive is camera-right for this level-turn comparison.

| Estimator | Heading change at second hold | Heading after return | Left-eye displacement at second hold / after return |
| --- | ---: | ---: | ---: |
| ZED VO | +41.73° | +0.77° | 61.3 / 8.5 mm |
| ZED VIO | +41.70° | +0.86° | 61.8 / 9.1 mm |

The two estimators agree on turn direction and approximate magnitude. Translation includes actual motion of the left eye around the hand pivot. On the short stationary clip, differences between the first and last 30-frame median poses were 0.006°/0.11 mm for VO and 0.072°/0.12 mm for VIO. The matched timestamp identifies the SDK frame. Isaac comparison, known metric translation, angular ground truth, independent timing and sustained full-workload qualification remain open.

## Shutdown

After the last SDK close the HID interface was still enumerated but its original `usbhid` driver was detached. Cleanup reattached that driver specifically to the ZED sensor interface and verified the USB topology and UVC format/rate against preflight. The recreated hidraw node inherited its original root-only permissions. The user-granted ACL on the ZED USB controller remained in place. The probe account had no camera handles, the runtime manager and web service were active, and no containers were running. The SDK stayed under the private experiment directory. The shared reservation was released and independently reacquired for a lock-availability check at 22:37 AEDT.

## Retained identities

The private experiment on Jah is `~/.local/state/robot-experiments/zed-2i-design-20261123/`. It contains both SVO2 files, operator cue times, per-unit calibration, probe sources, private logs, kernel timing/metadata and the extracted SDK. Use the following SHA-256 identities to verify retained inputs and evidence.

| Artifact | SHA-256 |
| --- | --- |
| SDK installer | `2fdfb1f8f9ee0050869eebf97c6719a87590587d06e0647de7ec7eb25aadc511` |
| Bundled NEURAL 5.9 model | `cd18c706534e7a16165cd294ce9e7588f1ee56b7754ecbf2540ae609cd2219a2` |
| Bundled NEURAL_LIGHT 5.11 model | `7cbcce385514e909144768b1ae8330a3c96dd423c22d67c850043dad269c2a78` |
| NEURAL_LIGHT accelerator 5.13 model | `8cc95dc50e86fd86110094ee395e2a2aa55fa6e21e385fe2e187d5e0df959b01` |
| Optimized GPU engine hash inventory | `75c9aae04177e114d71517fe0640f793fb9ff9163eff9447b8c7bb02872f95a4` |
| 30 / 60 Hz raw video timing logs | `910a4507320ed42e8a7f2101675e489908630ebe0aefedbabd81def619ea8af0` / `4e24ed70f34c6cfe07d68db4c5cbf63e8a05a1c4b15638e52379a9e7f668c162` |
| 30-buffer metadata sample | `6217cf6bdb45098431b7d792b05efcbb3d0c162a50b4aebe6111226c575be1bb` |
| 1,000-buffer wrap sample | `cf248bd20817a953c07aca31697bb41beca7acc0c56417cfb5591bc047a89d18` |
| Capped SDK/UVC raw metadata | `ffb65852da983fc949a677092f6a9c317069200887fd445fe75663bdfd239da8` |
| First SDK probe source / open log | `1b0ab4bd4900ccb90930516de3b3c5b475b86310a071f3ee8e43a738c98da260` / `882fcc613bd88bc78246471ae64f7bd92b916f7efa785835ad1e73b83aa28f13` |
| SDK capture/depth summary, five runs | `c58171cbf79f3d8d634dbf09836a5287aef70c1cd5bf541618ed6e1f1c3bb10b` |
| Stationary SVO2 (147,881,477 bytes) | `cd126a742fbe448816f0310233ea9cbce2bd54ce283256358ef791bedea6b71e` |
| Hand-rotation SVO2 (881,637,533 bytes) | `953ad38a1555c7b14c656e70a7fc808532bab50307b5329e7110db9518ad4ebd` |
