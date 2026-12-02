# ZED 2i USB bench qualification on Jah

The normal robot launcher supports **odometry Off** with the existing `zed-720p30-neural-gpu` camera profile. It delivers calibrated RGB and aligned optical-Z depth. NVIDIA cuVSLAM consumed real ZED measurements in both diagnostic modes. Production VO and VIO remain unavailable because the physical midpoint of either eye is unknown. VIO also lacks an unambiguous original sample identity. A binocular cover produced a large pose error while tracking status stayed successful.

| Mode | Live camera or estimator rate | Original capture association | Stationary drift over 31 s | 340 mm left slide / approximate clockwise turn | After stationary binocular cover |
| --- | --- | --- | --- | --- | --- |
| Off, normal launcher | 29.998 Hz on each of two starts | 450 + 450 atomic RGB-D frames, zero sequence gaps | No estimator | No estimator | No estimator |
| Stereo VO, diagnostic | 29.52 Hz | 308/308 submissions with exact pose and successful status | 3.50 mm / 0.308° | 330.28 mm (−9.72 mm) / −45.51° | 106.326 m residual |
| Stereo-inertial VIO, diagnostic | 29.81 Hz | 310/310 submissions with exact pose and successful status | 0.61 mm / 0.063° | 323.21 mm (−16.79 mm) / −45.60° | 0.214 m residual |

The rates come from live operation. Drift, motion and cover results come from replay of two fresh physical recordings through the same native estimator. The diagnostic join traces an estimate to a particular stereo grab and its pixels. Neither module emitted a production robot odometry estimate. [Machine-readable results](measurements.json) · [Bench commands](bench.md)

The follow-up [GEN_3 comparison](gen3-comparison.md) replays these same motion and cover recordings through SDK VO and VIO and compares visual support frame by frame.

## Jetson, device and software

Jah reported NVIDIA Jetson Orin NX Engineering Reference Developer Kit, Ubuntu 24.04 arm64, L4T `39.2.1-20260806224157`, kernel `6.8.12-1021-tegra`, CUDA toolkit `13.2.2-1`, TensorRT `10.16.2.10-1+cuda13.2` and ROS Jazzy base `0.11.0-1noble.20261006.040749`. L4T identifies the JetPack 7.2.1 family. The video link negotiated 5,000 Mb/s and the separate sensor controller negotiated 12 Mb/s. Camera and sensor firmware reported 1523 and 777. The bench reused the private Stereolabs 5.6.0 build for L4T 39.2. The SDK was absent from the global installation path. The bench account initially lacked sensor access. A per-device ACL supplied access to the attached controller and its hidraw node. [NVIDIA JetPack archive](https://developer.nvidia.com/embedded/jetpack-archive) · [Pinned dependencies](../../../sources.json)

| Tested item | Identity |
| --- | --- |
| Camera base / feature pin | `09aeb6e54372fe1a40bc382b2973d18c42d8087c` / `b428b1de8f7be8620e55a2c1572c1c628f4219aa` |
| Deployment base | `36e8f236bbf85d44736ef0596ab044c5e6aa29b4` |
| Odometry dev replay tools / deployed odometry pin | `cb88983e3de411d645a1251af78aef1fca37c729` / `4e5512e5a0e5df09811e714ae5f6a9478a516714` |
| Runtime dev / deployment pin | `0cd8ed1e0f53e40722ff1af4cf34de150294743f` / `f8d6abcab9ce3eb709a130478aa892b843140d86` |
| Private underlay / everyday selected release | `r20261124-zed-dev` / `r20261123-web-cli` |
| SDK installer / runtime library SHA-256 | `2fdfb1f8f9ee0050869eebf97c6719a87590587d06e0647de7ec7eb25aadc511` / `40473a58b994080bcffbf18a58ce62fc45c620d476e7d37cdeeb8619c9d1b9eb` |
| Production ZED provider / private stereo overlay SHA-256 | `e254c47156f5ca1e92b6437e3383c7c2551b68703faca421cfecc664c2a0c053` / `6bd3ac399888b0d0b3361a994cb29ea1bf110425f3f948c47cdc2b97cfc93c9c` |
| Isaac ROS Visual SLAM / cuVSLAM | `4.6.0` / `15.0.0+33da606` |
| Isaac library / SVO replay executable SHA-256 | `6fb1ca227d92ae842f7cf410a0ee3c598d7d87ed80082ae9daa7713a5cd23107` / `d9ef758e8822ca3164eb80662e0bdf19eaebf6d4807e413351b13c9dd696e274` |
| Same-host Fast DDS XML, publisher and estimator | `3bdb61173ece7c2e742c1b41fabf35ffe48118729c265cbd19bd0cd19e7efe90` |
| Replay preset SHA-256, VO / VIO | `8835cc436886270700c69530332416bf832c741229276099483df1ca8b467853` / `c8037364930293a3360b7e6e5c1f5d949da3f77d70fc7b66e93b52472ae1f189` |

### Previous work on Jah

Two 900-second stationary runs on 24 November already fed a physical ZED 2i to native Isaac with both TensorRT detectors running. VO returned 25,183 successful poses from 25,183 acquired pairs, VIO 24,809/24,809. Detector rates were 27.98 and 27.57 Hz. The SDK drop counters advanced 1,816 and 2,189. VIO delivered 355,197 individually stamped IMU samples at 394.66 Hz. Each eye carried the same SDK IMAGE stamp. These results establish sustained throughput and software association. [Historical two-run report and ledgers](../2026-11-24-zed-live-isaac/README.md)

The SDK 5.6.0 workstation study in `robot_sim` retained calibration and timing summaries for 1,200 stationary frames and 1,201 guided frames. The capture-associated ROS reader at `45b1d90` and its later policy-unit revision `95b4a3c` still require the source exposure references. The camera bench needed no estimator or driving-policy change. [Workstation evidence](https://github.com/pbeuchat43/robot_sim/tree/a219f09/models/cameras/zed-2i) · [Capture-associated reader](https://github.com/pbeuchat43/visual_odometry/commit/45b1d90) · [Later policy convention](https://github.com/pbeuchat43/visual_odometry/commit/95b4a3c)

## Exposure and clock evidence

Stereolabs defines IMAGE as the end of exposure. On this USB camera, the direct center query returned zero on every tested frame. `isCameraSettingSupported(EXPOSURE_TIME)` returned false and the microsecond query returned `INVALID FUNCTION PARAMETERS`. Two fixed controls, 25 and 75 percent, each produced 90 frames. Their sampled median left brightnesses were 45.88 and 99.57 on the 0–255 scale. Neither setting supplied an applied duration attached to a particular capture. In the separate operator-paced automatic exposure test, 2,752 frames showed one-second median brightness going from 100.5 to 2.0 and back to 116.8. The exposure readback stayed at 67 percent and the center query remained zero. [SDK clock and event definitions](https://docs.stereolabs.com/docs/development/zed-sdk/modules/sensors/time-synchronization) · [Camera controls](https://docs.stereolabs.com/docs/development/zed-sdk/modules/camera/camera-controls)

Both eyes come from one side-by-side UVC capture. The probe matched a unique kernel sequence and PTS to every grab on the guided and cover takes. The maximum absolute SDK IMAGE to kernel timestamp residuals were 153 and 173 ns. In the earlier fixed-control trials 89/90 grabs in each window had a unique match. All 90 pairs in each file decoded. SDK CURRENT lay inside the surrounding host CLOCK_MONOTONIC reads throughout both guided takes. Median image-to-grab-return delay was about 32.5 ms. Linux marks the UVC event as start of exposure, while the SDK documents IMAGE as end. Their close agreement on this host cannot measure the optical duration.

The observations establish one host time domain for the SDK image and sampled IMU timestamps and a unique software key for each matched grab. Per-eye optical event, row reference, applied duration, physical IMU-to-image offset and uncertainty have no independent measurement here. There was no optical fixture. The physical eye-midpoint skew therefore has **no demonstrated upper bound**. Deriving either midpoint from the control setting would not establish the contract's 1 ms bound. The camera keeps the exposure fields unknown and the deployment offers no ZED VO/VIO mode. [Camera contract](https://github.com/pbeuchat43/rgbd_camera/blob/b428b1de8f7be8620e55a2c1572c1c628f4219aa/docs/interface-v1.md)

## IMU identity

The probe preserved complete SDK batches, raw repeats and individually timed six-axis samples. Motion and cover delivered 30,012 and 19,919 distinct samples at 394.70 and 394.68 Hz. All six calibrated axes and timestamps round-tripped exactly through SVO2. The batches contained 26 and 11 repeated mapped times with identical calibrated payloads. Samples bracketed 2,249/2,250 and 1,499/1,500 image events, with widest brackets 4.19 and 4.59 ms. A capture-window boundary lacked a bracket in each take.

A diagnostic on the SDK's own USB interrupt completions observed a 64-bit native MCU tick, nominally 39.0625 µs per tick. The separate frame-sync count advances with video pulses. During the first open, 1,891 valid packets all advanced 64 ticks apart. All 1,343 SDK entries could be paired by six-axis values to a single packet, including one repeated tick. On reopening, 2,088 packets had 2,086 steps of 64 ticks and one startup step of 12. Of 1,579 SDK entries, 1,578 had a unique signature and one had multiple possible source packets. The raw cadence of 400 Hz and mapped SDK cadence of about 394.7 Hz also differ. The observer sent no additional USB requests. [Vendor packet layout](https://github.com/stereolabs/zed-open-capture/blob/master/include/sensorcapture_def.hpp)

The SDK does not attach that raw tick or an original packet counter to each calibrated sample. Value matching fails for a repeated six-axis signature, and the video counter cannot identify samples between images. Production VIO needs a trustworthy hardware identity with defined cadence, drop, duplicate and reopen behavior, plus verified gyro-time and accelerometer-bracket provenance. No derived counter or inferred association is published as `Motion`.

## Images, launcher and transport

The selected camera profile produced rectified 1280×720 BGR8 colour, aligned 16UC1 optical-Z depth in millimetres, and both CameraInfo streams. The right eye is 119.894 mm along optical +X from the left. Both rectified eyes had the same K and zero distortion within each open. For the guided take, fx = fy = 524.211 px, cx = 638.933 and cy = 366.324. The cover take had fx = fy = 524.527 px. The SDK optical basis is right, down, forward. The factory IMU-to-left-camera translation was (+23.061, −0.217, −2.000) mm. Each private session retained the full factory calibration, raw and rectified geometry and the full rigid transform. Chassis mounting extrinsics were outside the bench measurement.

The left-only cover darkened the left view while the right remained bright. In one rectified pair from each take, 76/78 and 87/88 mutual SIFT matches had positive disparity. Independent fundamental-matrix fits retained 52 and 57 inliers, all with positive disparity. Their vertical absolute residuals were 0.43/1.45 px and 0.40/1.01 px (median/p95). Including outliers, p95 was 23.79 and 32.54 px. This supports eye ordering and rectification on this scene.

With the final camera pin, two normal CLI starts in domain 88 reached their first frame in 7.07 and 7.47 s, with distinct capture generations. Each 15-second settled window delivered 450 atomic RGB-D frames, zero sequence gaps, zero clock discontinuities, zero rejected pairs and zero SDK drop-counter increase. The reader's p95 frame age was 72.7 ms on both runs. All standard topics delivered 450 messages except the first window's standard depth subscription, which delivered 449. The sampled depth was 77% valid in each take. The manager reported no estimator in Off. An earlier pair also passed. One separate start reported no matching SDK serial and produced no data. Discovery and subsequent launches succeeded. The original pilot also exposed a stop/start race in the fixture. The current fixture waits for the manager to release perception ownership.

Fresh diagnostic runs used domain 90 and the same-host Fast DDS profile on camera, estimator and bag. VO submitted 308 pairs in a 10.40 s successful-pose span, VIO 310 in 10.37 s. Each submission had matching finite pose and successful status. There were five and two missing sequence numbers within the respective successful-pose spans. The stereo send queue dropped five and zero pairs respectively. These counters overlap. The maximum SDK/UVC join residuals were 365 and 171 ns. VIO sent 4,235 IMU samples in the session and suppressed two repeated mapped times.

The live MCAP readers deserialized every stored message. The recorder subscribed after tracking began and saw 231 VO and 238 VIO complete intersections of both mono eyes, both CameraInfo messages, pose and successful status. The VIO bag held 3,157 distinct IMUs and one more left image than right. Original capture sequence and generation come from each recording's companion ledger. The historical overlay uses IMAGE on both eyes and publishes no production StereoCapture sidecar. The ROS backend selector and production mode eligibility remain independent.

## Physical motion and recovery

The operator slid the camera 340 mm to the left, turned approximately 45° clockwise at the far mark, reversed the turn, and began the return slide. Translation errors in the table are signed body-left component errors. Full displacement magnitudes were 332.56 and 325.51 mm. Hand placement and incidental tilt contribute to this bench comparison. The angle was approximate, and the recording ended during the return slide. Neither angular error against a surveyed reference nor final return-position error is available.

The guided and cover takes acquired 2,250 pairs at 29.59 Hz and 1,500 pairs at 29.72 Hz. UVC sequence gaps were 52 and 24, and SDK dropped-frame increments were 31 and 14. All original unrectified mono pixel pairs passed per-eye CRC32 readback. The SVO image times were truncated to microseconds, losing 847 ns and 827 ns in the two takes. Restoring the exact live SDK stamp from the companion ledger recovers the original UVC capture within its device and generation. Every replay pose and successful status joined to one of those audited captures in both modes. The comparison used 0.75× wall-clock replay, with unchanged recorded measurement times.

During the stationary binocular cover, both modes reported successful tracking on **all 266 dark pairs**. Peak displacement from the clear reference during darkness was 97.725 m in VO and 0.181 m in VIO. After uncovering, 41 recorded pairs remained. The final 12-pair median was still 106.326 m away in VO and 0.214 m in VIO. Repeating the same VO replay reproduced the 106.326 m result. No loss flag or return to the reference was observed, so a reliable reacquisition time cannot be reported. The separate room-light run above records the confirmed lighting change.

**Car trial scope.** Camera-only RGB-D logging is ready for a mounted trial after enrolling the installed camera and measuring the vehicle mount. Steering or localization from either ZED odometry mode remains unqualified. Admission needs per-eye optical timing with quantified uncertainty and a demonstrated response to visual loss. VIO additionally needs original IMU sample identity and timing provenance. A measured turn reference and a longer clear tail would allow angular accuracy and recovery time to be scored.

The final private build passed all eight camera CTests and 31 deployment tests (19 configuration, seven odometry, three ZED, two launch). The normal manager and web services were active at handback, the sensor controller was bound to usbhid, the video device was idle, and the bench reservation was free. Private images and device identifiers are excluded from these published results.
