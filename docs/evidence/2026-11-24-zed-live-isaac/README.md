# Live ZED 2i, NEURAL depth and Isaac ROS odometry on Jah

Both Lucid TensorRT detectors sustained **27.98 Hz with Isaac VO and 27.57 Hz with Isaac VIO**. The earlier ZED SDK runs delivered 29.84 and 29.73 Hz respectively. Isaac returned successful poses for every stereo pair acquired in each 900-second window. The SDK configurations delivered the lower detector latency and higher throughput on this stationary 15 W bench.

## Four 900-second runs

Each run used 720p30 capture, NEURAL depth on the GPU, and the same detector engines. The two Isaac runs each began their 15-second warmup after the camera, both detectors and an exact-stamp successful pose were ready. The SDK windows began after a 15-second detector warmup. [SDK baseline](../2026-11-24-zed-latency/README.md)

| Estimator | Cone / COCO rate (Hz) | Cone / COCO p95 (ms) | Both detectors p95 / p99 (ms) | Qualified poses / measured captures | Pose ready p95 / p99 (ms) | Both detections and pose p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ZED SDK VO | 29.84 / 29.84 | 90.35 / 94.24 | 94.24 / 96.12 | 26,857 / 26,860 | 51.22 / 52.70 | 94.24 |
| Isaac VO | 27.98 / 27.98 | 125.63 / 128.98 | 128.98 / 130.94 | 25,183 / 25,183 | 107.50 / 109.87 | 128.98 |
| ZED SDK VIO | 29.73 / 29.73 | 90.76 / 95.77 | 95.78 / 109.79 | 26,748 / 26,757 | 52.39 / 68.36 | 95.78 |
| Isaac VIO | 27.57 / 27.57 | 125.98 / 129.52 | 129.55 / 132.71 | 24,809 / 24,809 | 109.31 / 117.94 | 129.55 |

Pose readiness ends at the in-process pose query for the SDK and at the external ROS odometry callback for Isaac. Isaac's p95 time to receive **both pose and successful status** was 107.87 ms in VO and 109.67 ms in VIO. Waiting for both detections, pose and status gave the same p95 as the last column at the precision shown. The SDK counts require the intended per-image fusion state. Isaac logged stereo-only or IMU-fused tracking as configured and reports overall tracking success for each image.

![COCO output rate and p95 capture-to-observer latency in each minute of the four runs](coco-by-minute.png)

## Where frames and time went

The two Isaac runs submitted every acquired stereo pair. All 25,182 VO and 24,809 VIO captures with both detector results in the observer window also had an exact successful pose. The VIO observer window also contained one unpaired COCO result. Each run stayed in a single camera generation, with zero clock discontinuities, detector replacements, stereo send-queue drops or duplicate pose or status stamps.

The SDK's dropped-frame counter increased by 1,816 in Isaac VO and 2,189 in Isaac VIO, compared with 139 and 241 in the SDK estimator runs. The camera status intervals cover approximately 899.8 seconds. The live input ledger independently recorded 1,813 VO and 2,188 VIO intervals over 50 ms between captures in the full windows. The corresponding Isaac logs reported image jitter. These gaps explain how Isaac can track every submitted pair while the full workload runs below 30 Hz.

Most of the extra detector age was already present when the SDK returned the frame to the camera process. COCO's p95 capture-to-grab-return age changed from **51.16 to 84.08 ms** in VO and **52.32 to 84.35 ms** in VIO. Its p95 detector processing time changed from 31.03 to 33.68 ms and from 31.86 to 35.02 ms respectively. These are separate distributions. The experiment changes stereo retrieval, ROS transport and the estimator workload together, so it cannot assign the added time to a single GPU or CPU operation.

A 45-second control prepared and published both rectified images without an Isaac subscriber. All 1,349 measured pairs were submitted, both detectors delivered 29.98 Hz, and both-result p95 was 113.83 ms. This checks the cost of enabling the camera-side feed. The sustained tests also include delivery to a subscriber and pose estimation. The earlier detectors-only NEURAL run sustained 29.98 Hz for 900 seconds with both-result p95 of 94.82 ms. [Feed control](measurements/feed-b.json) · [Detectors-only baseline](../2026-11-24-zed-latency/measurements/neural-off.json)

## Stereo timestamp and IMU checks

The largest absolute difference between an accepted SDK stereo timestamp and its matched kernel UVC timestamp was **227 ns in VO and 222 ns in VIO**. VO published zero IMU samples. VIO published **355,197 strictly ordered IMU samples** in its measurement window (394.66 Hz). Every measured stereo pair had a sample on each side in the published stream. The widest bracket was 5.07 ms. Across the whole VIO session the feed discarded 130 duplicate SDK IMU timestamps and saw zero batch errors, regressions or queue overflows. These measurements verify input availability and timing. Isaac does not expose per-image visual versus inertial contribution through this status.

## What the timings measure

One process owned the live USB 3 ZED 2i. The production RGB-D path ran ZED SDK 5.6.0 NEURAL depth on Jah's Orin NX GPU and fed aligned depth and rectified left colour to the cone and COCO TensorRT detectors. A private camera overlay retrieved the two rectified 1280×720 mono images from the same SDK grab for Isaac ROS 4.6. The benchmark ran the native estimator with mapping disabled. VO requested stereo only. VIO additionally requested the SDK's batch of live IMU measurements, each stamped at its own sample time. Both modes used the SDK calibration for the attached camera. The workload ran in Jah's 15 W profile with recording and viewing off.

Each eye and its CameraInfo carried the same SDK `TIME_REFERENCE::IMAGE` stamp on Linux `CLOCK_MONOTONIC`. The provider required a unique UVC event within 1 µs of the SDK stamp. The observer used the matched UVC start-of-exposure event as the origin for latency, as in the earlier SDK runs. This convention supports exact associations across both detectors, stereo, and estimator output. The USB ZED 2i's physical per-eye exposure midpoints remain unmeasured. The production ZED odometry selector remains Off.

The detector rates count arrivals at the external ROS observer in each fixed window. Dual readiness is the later arrival of the two results for one capture. A qualified Isaac pose requires a finite odometry message with the expected frames and a successful tracking status at **exactly** the submitted stereo stamp. Coverage counts qualified poses for acquisitions in the window. Pose rate counts qualified pose arrivals in the window. Frames crossing a window boundary can make the two counts differ. All-three readiness waits for the later of both detector arrivals and the associated pose. The numeric results also time the arrival of the successful status.

Isaac pose timing includes stereo transport, estimation and ROS delivery. Detector timing uses the same endpoint across all four runs. This stationary bench measures processing and delivery. Motion agreement was tested separately with a shared hand-turn recording. [Recorded turn comparison](https://github.com/pbeuchat43/visual_odometry/blob/dev/docs/zed-svo-comparison.md)

## Evidence and repeatability

The numeric summaries contain the detector and depth engine hashes, source revisions, measured stage and per-minute distributions, resource samples, SDK and ROS counters, input calibration digest and private ledger hashes. Independent checks on Jah rejoined the raw captures, both detector results, poses and statuses and reproduced the aggregate counts and all-three latency percentiles. [Isaac VO measurements](measurements/vo-900.json) · [Isaac VIO measurements](measurements/vio-900.json)

The private camera patch applies to `rgbd_camera` commit `bce20b83ab6a970badc08b3f22f8ecb1d26497fc`. Both sustained runs loaded overlay SHA-256 `6bd3ac399888b0d0b3361a994cb29ea1bf110425f3f948c47cdc2b97cfc93c9c`. The first VO pilot exposed a namespace remap inherited from the perception container. It sent zero stereo pairs and never entered a measurement window. The measured overlay preserved the private publisher's namespace, and each estimator passed a 45-second live check before the sustained runs. The feed-only control used the earlier overlay. Both estimator logs identify native Isaac ROS 4.6.0 and cuVSLAM `15.0.0+33da606`. [Camera patch](live-stereo.patch)

The private launchers, effective presets, per-run calibration, raw timing ledgers and independent audit are on Jah under `~/.local/state/robot-experiments/zed-isaac-live-20261124/`, in `input/`, `isaac/` and `runner/`. The sustained cases are `runner/vo-900` and `runner/vio-900`. At handback, the private runtime sockets were closed, the ZED sensor was bound to `usbhid`, and Jah's deployment selection, management process IDs and power profile matched the pre-run state. The host reservation was released.
