# ZED 2i detector latency and merge verification on Jah

The ZED 2i ran rectified 1280×720 colour, aligned depth and both Lucid TensorRT detectors on Jah's Orin NX at its existing 15 W setting. The 900-second latency windows had no recorder or viewer. NEURAL and NEURAL_LIGHT ran on the Jetson GPU. The reference OAK-D and D455 were connected to USB 3 on the same host. Private installations, ROS domains and runtime state kept the tests separate from Jah's everyday deployment.

Both detectors sustained 29.98 Hz with default NEURAL depth. NEURAL_LIGHT delivered 29.91 Hz and reduced the p95 wait for both results by 18.27 ms. Experimental SDK VO and VIO also exceeded 29 Hz. VIO had the larger long-tail delay. The short media comparison measured 28 Hz with three-track recording and about 25 Hz with a decoding viewer added.

## Sustained ZED latency

Rows labelled SDK VO or VIO include the private GEN_3 measurement described below. Each run waited for fresh outputs from both detectors, warmed up for 15 seconds, and then measured exactly 900 seconds. The Off cases used the candidate release's unchanged camera and detector binaries and their stock profile settings. The SDK configuration and writable session directories were isolated per profile. The external observer used the host monotonic clock. Each age begins at the matched kernel USB start-of-exposure event. The SDK supplies no measured exposure midpoint on this USB camera. Physical scene-to-display latency would need an optical reference.

| Depth and odometry | Model | Hz | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) | Above 100 / 200 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| NEURAL Off | Cones | 29.978 | 89.47 | 90.02 | 90.61 | 133.58 | 2 / 0 |
| NEURAL Off | COCO | 29.978 | 92.39 | 94.82 | 96.04 | 137.60 | 2 / 0 |
| NEURAL_LIGHT Off | Cones | 29.909 | 67.78 | 76.55 | 77.47 | 115.78 | 1 / 0 |
| NEURAL_LIGHT Off | COCO | 29.909 | 65.37 | 69.09 | 70.57 | 86.08 | 0 / 0 |
| NEURAL + SDK VO | Cones | 29.844 | 89.76 | 90.35 | 91.18 | 136.31 | 9 / 0 |
| NEURAL + SDK VO | COCO | 29.844 | 92.41 | 94.24 | 96.12 | 140.65 | 12 / 0 |
| NEURAL + SDK VIO | Cones | 29.730 | 89.80 | 90.76 | 105.00 | 131.36 | 400 / 0 |
| NEURAL + SDK VIO | COCO | 29.729 | 92.52 | 95.77 | 109.25 | 136.55 | 559 / 0 |

Both-result readiness uses the later result for the same source, generation and sequence. Each detector rate counts observer arrivals within the same time window. A result crossing a boundary can contribute to the single-model counts. Camera counter deltas use the first and last status samples in the observation window.

| Depth and odometry | Captures with both results | Cone-only / COCO-only | Both completed p95 (ms) | Both arrived p95 / p99 (ms) | Lowest full-minute cone / COCO rate (Hz) | SDK drops in status window |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| NEURAL Off | 26,980 | 0 / 0 | 93.04 | 94.82 / 96.04 | 29.92 / 29.92 | 19 |
| NEURAL_LIGHT Off | 26,918 | 0 / 0 | 74.62 | 76.55 / 77.47 | 29.85 / 29.87 | 81 |
| NEURAL + SDK VO | 26,860 | 0 / 0 | 92.43 | 94.24 / 96.12 | 29.72 / 29.72 | 139 |
| NEURAL + SDK VIO | 26,756 | 1 / 0 | 93.93 | 95.78 / 109.79 | 29.07 / 29.07 | 241 |

In minute 8 of VIO, 397 of the 400 cone batches over 100 ms and 550 of the 559 COCO batches over 100 ms arrived within one 41-second interval. Capture to SDK grab return took 78.09 ms at p95 in that minute and 51.43 ms across the other fourteen. The detector, ROS delivery and SDK pose query showed little change at p95. No inertial-only frame coincided with a detector age above 100 ms. This locates the delay by the time the SDK returned a grab. Its underlying cause remains open. [Minute 8 stage timings and telemetry](measurements/vio-minute-8.json)

![Per-minute p95 and p99 detector ages over the four ZED runs](latency-by-minute.png)

The [per-case measurements](measurements) include per-minute rates and tails, capture-to-SDK return, wait for detector start, preprocessing, inference, postprocessing, completion-to-observer delay, camera and detector counters, resource samples, and hashes for the private numeric records. Stage percentiles describe separate distributions. Raw timing ledgers and private camera identities stay on Jah.

## Private SDK odometry

The benchmark enabled positional tracking on the camera owner's existing SDK handle. All three conditions used the same instrumented library, rectified RGB-D feed and Lucid detectors. The control left pose processing off. VO and VIO used GEN_3 with automatic compute preference, area memory, floor/gravity origin alignment and pose smoothing disabled. Only VIO requested IMU fusion. The probe read the camera pose after a matched grab, recorded status and monotonic query completion in memory, and wrote the records after capture stopped. The image timestamp, camera generation, kernel sequence, acquisition time and grab return identify matching detector and pose observations. The reported pose rates and ages count rows with an OK tracking state, a valid same-image pose, available odometry and the intended fusion state.

The 60-second instrumented Off control delivered 29.95 Hz per detector and 94.11 ms dual-observer p95. Separate 30-second VO and VIO checks verified actual visual and visual-inertial fusion before the sustained runs. The [benchmark patch](sdk-pose-probe.patch) applies to camera commit `bce20b83`. Its resulting provider source has SHA-256 `43b953d21dfc8579ed2aaaa524faabe7ea3bcb4a00a249c0bc6f6f4aeb6c88b0`. The probe did not publish ROS poses. Its timing ends when the SDK query returns. Public Isaac VIO timing includes transport to an external observer.

| NEURAL depth | Exact, valid poses in intended fusion mode / SDK rows | Valid pose Hz | SDK pose ready p95 / p99 (ms) | Both observed detections and matching pose p95 (ms) |
| --- | ---: | ---: | ---: | ---: |
| SDK VO | 26,857 / 26,860 | 29.841 | 51.22 / 52.70 | 94.24 |
| SDK VIO | 26,748 / 26,757 | 29.720 | 52.39 / 68.36 | 95.78 |

All 26,860 VO rows and 26,757 VIO rows carried a valid exact-image pose with an OK tracking state. VO reported unavailable fusion on three rows, each with insufficient visual features. VIO used inertial-only fusion on nine rows. Five of the nine inertial-only rows were isolated and four occurred consecutively. The strict pose rates exclude those frames.

The stationary bench measures processing and delivery under these conditions. Tracking accuracy, metric scale and motion performance require a separate trajectory reference. Public ZED VO/VIO remains Off under the production exposure-midpoint contract.

A subsequent live ZED experiment ran native Isaac VO and VIO with the same NEURAL depth and both detectors for 900 seconds each. It used the SDK stereo-pair timestamp and matched every submitted pair to a successful pose. [Live Isaac latency and throughput comparison](../2026-11-24-zed-live-isaac/README.md)

## Same-host reference cameras

All four reference runs used the same 720p30 RGB setting, both TensorRT detectors, and no recording or viewing. Detector age ends at the external ROS observer. Dual readiness is the later arrival of two results with the same capture identity. For public Isaac VIO the cone/pose readiness column waits for pose samples bracketing the cone capture, using the existing 50 ms maximum bracket. Its start event follows each provider's exposure timing contract. The ZED uses its verified USB start-of-exposure event.

| Camera and public mode | Cone / COCO Hz | Cone / COCO p95 age (ms) | Both ready p95 (ms) | Pose p95 (ms) | Cone and pose bracket p95 (ms) |
| --- | ---: | ---: | ---: | ---: | ---: |
| OAK-D Off | 30.00 / 30.00 | 71.73 / 72.58 | 72.62 | — | — |
| OAK-D Isaac VIO | 30.00 / 30.00 | 76.97 / 76.66 | 78.03 | 52.56 | 92.01 |
| D455 Off | 29.95 / 29.97 | 65.48 / 66.31 | 66.64 | — | — |
| D455 Isaac VIO | 29.97 / 29.97 | 54.09 / 52.88 | 54.69 | 48.76 | 66.20 |

Each reference camera remained in a single generation with zero pair rejections and clock discontinuities. The lower D455 detector ages with VIO include a change to its acquisition profile. It uses 640×480 native depth aligned to 720p RGB in VIO and native 720p depth in Off. The OAK VIO profile also changes mono exposure policy. These one-minute comparisons supplement the [earlier 900-second VIO qualification with recording and a viewer](../2026-11-15-vio-release-qualification/README.md) and the [earlier Off/native/Docker comparison](../2026-11-13-visual-odometry/README.md).

## Throughput with two TensorRT detectors

The earlier 900-second runs established 25.54 Hz for NEURAL and 24.72 Hz for NEURAL_LIGHT with both detectors, a decoding WebRTC viewer and RGB, depth and combined-overlay recording. To isolate the contribution of media processing, three 45-second measurements kept both detectors and NEURAL_LIGHT GPU depth active. Each used the same earlier installed release, `7e77117` with camera `e20545c`, detector `f060352` and runtime `af3c2b3`. Each measured interval followed ten seconds of warmup. [Measured SDK counters, detector ages and host telemetry](media-ablation.json)

| Media enabled | Camera Hz | Cone / COCO Hz | SDK-reported drops in interval | Median GPU activity | Mean CPU use across cores, median |
| --- | ---: | ---: | ---: | ---: | ---: |
| Neither | 29.96 | 29.98 / 29.96 | 2 | 45% | 26% |
| Three recording tracks | 27.98 | 28.02 / 28.00 | 90 | 44.5% | 40.7% |
| Three tracks and a decoding viewer | 24.73 | 24.76 / 24.73 | 236 | 43% | 43.6% |

Each run had zero pair rejections, overwritten provider frames and detected clock discontinuities. The first full trial timed out before confirming a decoding viewer and supplied no throughput interval. The successful full trial decoded 1,296 viewer frames and finalized 1,424 RGB, 1,424 depth and 1,423 annotated frames across two segments per track, including warmup and finalization.

At these settings the Jetson sustained nearly 30 Hz with GPU depth and both detectors. Enabling recording reduced the measured detector rate by about 2 Hz. Adding a decoding viewer reduced it by a further 3.3 Hz. The increasing SDK drops place the loss upstream of detector output. One-second telemetry covers CPU and GPU averages. Distinguishing frame-deadline misses, memory traffic, CPU image conversion, and encoder scheduling requires per-stage timing. The [earlier sustained results](../2026-11-23-zed-2i-implementation/README.md) remain the longer-duration evidence.

## Clock association and explicit restart

Camera commit `bce20b83ab6a970badc08b3f22f8ecb1d26497fc` built with the ZED provider enabled on Jah. All eight CTests passed. The new synthetic test uses the production SDK-to-USB timestamp matcher and the ROS camera node. It checks the 1 µs boundary, ambiguity, an isolated −10 ms offset and a persistent +10 ms offset at 30 Hz. The isolated mismatch loses one frame and subsequent matching frames retain their generation. The persistent mismatch reaches `raw_acquisition_stalled` and stops the provider. An explicit restart publishes under a fresh generation. The offsets are injected in the test fixture. The physical device supplied no such clock fault during testing.

## Normal ZED installation and restart

The ordinary installer staged and selected a new private ZED-only release with the default NEURAL GPU site on Jah. The installed catalog contained nine modes with `zed-both` as default. The installed source manifest matched the candidate pins, and `doctor` passed. Both detectors delivered fresh results in the initial run.

One immediate restart stopped at USB permission preflight. The kernel logged a ZED disconnect and re-enumeration, and the new sensor node had lost the temporary account ACL. The operator restored access. Two subsequent consecutive installed runs then produced 361/360 and 360/359 fresh cone/COCO batches in their respective 12-second observation windows. Each run stopped cleanly, restored the sensor's `usbhid` binding and used a new camera generation. These are acquisition and lifecycle checks. One overlapped the beginning of the legacy SDK build. The [serial-scoped host setup](../../operations.md) supplies the persistent device permissions for a provisioned site.

## Existing OAK-D/D455 site

An isolated copy of Jah's everyday camera selection kept both 720p30 profiles, the OAK default, both detectors and the existing Docker VO/VIO options. The fresh installation compiled both native SDKs, ROS packages, TensorRT engines, native video and the odometry image. Ten installer stages completed in 3,563 seconds. The camera was configured with `OAK=ON`, `REALSENSE=ON` and `ZED=OFF`. Its SDK prefixes contained DepthAI and librealsense. Selecting the completed release reused all 17 build commands and `doctor` passed. The catalog matched all 24 expected mode IDs and the `oak-both` default. All 77 deployment unit tests passed, including assertions for the exact legacy catalogs with odometry enabled and disabled.

## Docker odometry image permissions

Both initial public Isaac VIO launches exited with Docker status 126 before a pose was available. The fresh installation ran under umask 077. Its image copied the generated odometry startup script with mode 0600 and root ownership. The site's runtime UID could read the startup script in the earlier working image, and received a permission error in the newly built one.

The repair sets the image script to 0644 during the Docker copy and checks that the runtime UID can parse it and read the package inventory before accepting the image. The new odometry commit is `4e5512e5a0e5df09811e714ae5f6a9478a516714`. Deployment `5559dc646248fb757daf217136a77c4db1ee5d84` pins that commit. The estimator and its ROS interface packages have identical contents to the earlier `19aefec` production pin.

The standard odometry installer rebuilt the image under umask 077 from the two exact camera and odometry sources. The same non-root account reproduced the permission failure in the previous image, then passed the readability and package checks in the repaired image `sha256:7b8c7d7304d2856562372130810890d65d407f4aecb6e46e10c5d3cea88385d1`. The final deployment bootstrap, site validation and all 77 unit tests passed. The post-repair legacy profile used the new image and verified existing SDK, ROS, model and runtime outputs from the ordinary fresh installation. The complete ten-stage installation described above retains its original revision.

At handback, Jah's everyday selection and management process IDs matched their recorded state, the 15 W setting was intact, the ZED sensor was bound to `usbhid`, and the benchmark camera owners, containers and sockets had closed. The host reservation was released.

The repaired public `oak-both-vio` and `d455-both-vio` modes each ran for a 60-second observation window after a 15-second warmup. The fixture selected each immutable image through the normal generated Docker launch recipe. OAK delivered 1,800 poses and D455 delivered 1,798. The original failed image and its installer receipt remained intact. A preliminary fixture retry selected Off and was excluded from VIO results.

## Candidate source identities

| Component | Local dev squash or production pin used in verification |
| --- | --- |
| rgbd_camera | `bce20b83ab6a970badc08b3f22f8ecb1d26497fc` |
| rgbd_object_detector | `af5efc541b97e8c0fa8311e1e05c9cdae61c1fd1` |
| robot_runtime | `f8d6abcab9ce3eb709a130478aa892b843140d86` |
| visual_odometry in the initial deployment | `19aefec49e7e848ff4162ec0b73c2da6d73e5677` |
| visual_odometry offline comparison tools | `005d5b0c1dbf6c8ecb00f961c39444f2551857e5` |
| robot_deployment before the Docker repair | `3438ae04532198342ca7d9a8681e4c546718e9ee` |
| visual_odometry after the Docker repair | `4e5512e5a0e5df09811e714ae5f6a9478a516714` |
| robot_deployment after repinning | `5559dc646248fb757daf217136a77c4db1ee5d84` |

The camera, detector and runtime bundles resolve to the three component pins in the consolidated deployment. The initial production odometry pin is on its `dev` history. The Docker repair advances the odometry pin while preserving the estimator code. The installers reused pinned downloads and the verified COCO export. The consolidated detector has the same exporter, export requirements and model descriptors as the source of that cached ONNX. Deployment revalidates the pinned ONNX digest and the exported descriptor.
