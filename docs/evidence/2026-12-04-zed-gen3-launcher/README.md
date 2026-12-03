# ZED 2i GEN_3 through the normal launcher on Jah

This bench uses the enrolled USB 3 ZED 2i, the native 1280×720 at 30 Hz
NEURAL/GPU acquisition profile and the existing perception runtime unit.
The camera owns the single SDK handle. Each public pose uses the SDK stereo-pair
IMAGE event. Its SDK pose timestamp must equal its SDK image timestamp, and the
original capture must match the kernel event within 1 µs. Physical per-eye
exposure midpoint, inter-eye midpoint skew and an external raw IMU sample ID
remain unmeasured.

## What the launcher delivered

The standard camera-only selection ran at 30 Hz. On the enrolled private
profile, `zed-camera-vo` and `zed-camera-vio` both tracked the leftward slide,
reported loss of vision during cover, and started a new association epoch on
recovery. These results support passive vehicle logging after mount calibration.
The full perception workload fell below 30 Hz in both modes.

| Normal launcher | RGB-D Hz | Stationary drift | 340 mm slide, 3D magnitude (error) | Left component | Right turn | Return residual before cover |
|---|---:|---:|---:|---:|---:|---:|
| Off | 30.00 | — | — | — | — | — |
| GEN_3 VO | 29.38 | 0.23 mm over 11 s | 348.14 mm (+8.14 mm) | 347.82 mm | 36.32° | 8.65 mm |
| GEN_3 VIO | 29.21 | 0.43 mm over 23 s | 345.30 mm (+5.30 mm) | 344.58 mm | 38.49° | 8.61 mm |

The two guided takes are separate physical repetitions. The tape marks measure
translation at the housing. The hand-set turn provides direction and approximate
magnitude only. Off uses a 3.40 s streaming interval after restart with zero
source sequence gaps and zero odometry publishers. Guided rates use all
recorded RGB-D frames over 111.0 s (VO) and 129.7 s (VIO), including the
deliberate input pause. The recordings contain 108 and 176 missing sequence
numbers respectively. Within the interior camera-status intervals the SDK
dropped-frame counters increased by 67 and 101. Sequence numbers and SDK
drops count different events.

| Binocular cover | VO | VIO |
|---|---:|---:|
| Recorded dark left frames | 194/194 `lost` | 274/274 `inertial_only` |
| Dark interval | 6.90 s | 9.67 s |
| First loss relative to first dark frame | same frame | 66.6 ms before |
| First visual anchor after first clear frame | 200.0 ms | 266.6 ms |
| Raw pose offset between stationary pre-cover and recovered holds | 52.0 mm | 3,293.4 mm |

The adapter issued one stale-input outcome during each deliberate camera
pause. Both guided recordings showed a new anchor and a subsequent continuous
visual increment after loss. In a separate whole-unit shutdown, the observer
expired the last 300 ms heartbeat at age 303.4 ms with zero publishers.
Consumers must enforce capture and heartbeat expiry even when arrivals stop.
Use consecutive, fresh visually supported outcomes in the same epoch. The
first recovered pose establishes a new origin. Using the inertial-only VIO
poses or subtracting raw world poses across the cover would pass the
stationary 3.29 m offset to the robot.

### Capture association and recorder boundaries

| Guided readback | VO | VIO |
|---|---:|---:|
| RGB-D frames / owner samples / public capture outcomes | 3,261 / 3,262 / 3,292 | 3,790 / 3,790 / 3,778 |
| Outcomes matched to both original RGB-D data and owner sample | 3,261 | 3,778 |
| Outcomes missing RGB-D / owner sample in bag | 31 / 30 | 0 / 0 |
| RGB-D frames missing a recorded outcome | 0 | 12 |
| Max SDK IMAGE to kernel event difference observed | 115 ns | 396 ns |
| Acquisition-to-outcome publication age, p95 | 60.24 ms | 60.08 ms |

All 31 unmatched VO outcomes preceded the first recorded image. All 30
missing owner samples preceded that subscription's first sample. Every VO
image from the first through the last had an exact three-way join. The
strict whole-bag audit correctly fails the guided VO recording. A fresh VO
restart with the recorder already subscribed passed that audit for every one
of 184 frames, owner samples and outcomes. Its estimator and camera generations
both changed. For VIO, the independent live observer received all 3,790
outcomes corresponding to recorded frames, including the 12 absent from the
bag's outcome topic. Each pose-bearing outcome in both guided bags passed
exact SDK image/pose timestamp equality. These checks measure digital event
association. The physical 1 ms inter-eye midpoint bound remains open.

### Two detectors, decoded viewer and concurrent recording

The operator selected `zed-both-vo` and `zed-both-vio` and enabled RGB,
annotated and depth recording. Each measurement covered about 20.2 s with a
stationary camera. A browser decoded the 640×480 viewer across a longer
23.1 s interval; the same camera generation persisted across attach and detach.
All six finalized H.264 tracks decoded on Jah. Their per-frame indexes matched
the segment and encoder counts. Every annotated frame carried both model entries.

| Loaded mode | RGB-D Hz | Outcome Hz | Continuous visual increments/s | Cones / COCO Hz | SDK drops / sequence gaps | Viewer frames decoded | Finalized RGB / annotated / depth |
|---|---:|---:|---:|---:|---:|---:|---:|
| VO | 24.30 | 22.65 | 17.32 | 24.31 / 24.30 | 114 / 228 | 542 | 456 / 456 / 457 |
| VIO | 25.50 | 25.55 | 21.55 | 25.55 / 25.55 | 90 / 180 | 544 | 520 / 520 / 520 |

The independent outcome observer counted 459 VO outcomes (454 visual, five
lost) and 517 VIO outcomes (516 visual-inertial, one inertial-only). Fresh
visual anchors accounted for 103 and 80 of those totals. The p95 publication
ages were 65.10 and 65.05 ms. Counters sampled from the camera status cover
20.0 s. VO recording dropped one RGB frame on overload; each mode rejected
one annotated input. A preliminary media session hit the site's disk reserve.
The table uses completed repeats with sufficient disk and a bounded recorder,
without a competing raw bag recording, readback or transfer. Sustained
vehicle motion, thermal endurance and driving accuracy remain untested here.
[Machine-readable results](results.json)

## Installation and scope

| Component | Identity |
|---|---|
| Platform | NVIDIA Jetson Orin NX Engineering Reference Developer Kit, L4T 39.2.1, CUDA 13.2 runtime, ROS 2 Jazzy, USB video at 5 Gb/s |
| Same unit, preceding bench inventory | JetPack 7.2.1 family, camera firmware 1523, sensor firmware 777 |
| Camera / SDK | `7eccd26b1de084d1268940f228ee85c98488d1ed` / 5.6.0 |
| Odometry | `8a50221c6c09352ca92be78ff43888bc13030673` |
| Deployment used for the bench | `55f46cc81c3fd964b2eada82d27489b000f2c293` |
| Runtime / detector | `f8d6abcab9ce3eb709a130478aa892b843140d86` / `af5efc541b97e8c0fa8311e1e05c9cdae61c1fd1` |
| Built ZED provider SHA-256 | `90d38beb04a1871ad6b9652ca47ad42d76a68af829ba7e07f6ed798fe5be4a28` |
| SDK library SHA-256 | `40473a58b994080bcffbf18a58ce62fc45c620d476e7d37cdeeb8619c9d1b9eb` |
| Same-host Fast DDS XML SHA-256 | `3bdb61173ece7c2e742c1b41fabf35ffe48118729c265cbd19bd0cd19e7efe90` |
| Frozen VO / VIO configuration SHA-256 | `c15d6580e5ec78777a0c7294207e4abbc80a6fdef5d686eb4408d1337208d767` / `5978989a74784269aa03b2c95e94792f61782b04cf4fa2818d5ce2d51d0209ce` |

A fresh private prefix on Jah reused the previously staged SDK, calibration,
detector engines and native media dependencies. The camera, camera interfaces,
odometry interfaces and SDK adapter were built from the pinned sources. The
deployment wheel came from the pinned checkout. All eight camera tests, four
adapter tests, twenty configuration tests and three ZED staging tests passed.
The private manager used ROS domain 88 and a separate data root. These runs
exercise ordinary CLI mode selection against a staged release. A full
from-scratch system installation and vehicle mounting remain separate checks.

## Interpreting the motion and cover measurements

The operator translated the camera 340 mm to the left. The right turn was an
approximate hand-set angle. Translation magnitude and its signed left component
are reported separately. Coordinates use the co-located camera body frame.
The comparison uses median poses during holds, with the same rigid transform
calculation as the earlier SVO comparison. The cover timing reference is the
first recorded left image below a sampled mean of 12/255 and the first image
at or above that level after the dark interval. Both lenses were covered by
the operator. The normal RGB-D recording contains rectified left colour and
aligned depth. The earlier SVOs provide original stereo and internal IMU replay
evidence. [Previous same-input comparison](../2026-12-03-zed-usb/gen3-comparison.md)

The original MCAPs, per-capture ledgers and enrolled site are private. For
readback, source the corresponding ROS setup and run the following from the
deployment checkout. Set `VO` to the pinned odometry checkout and `bag` and
`generation` to the selected recording and camera generation.

| Private recording | SHA-256 identity |
|---|---|
| Guided VO, checksum manifest covering all 12 MCAP segments and metadata | `3304a2d00f8b896786a9f19a9390f631c7caf05ff3136889044d5ac20c932310` |
| Guided VIO, single MCAP including later stationary VO tail | `eae5d348945449a4df179b86a40c783e9903b29f63a00c889b388377c4d1dc2a` |
| Subscribed-before-start VO repeat, single MCAP | `1abdc5eed553431bd8020d0f1d5561b1122d3cf4eee0f7f97793a8109602d092` |
| Camera-only Off, single MCAP | `2ec38bd71ee5fa7d3eb4de9cc5c1da16c645042742f397565adcfc1e8a391356` |

```bash
python3 tests/audit_gen3_bag.py "$bag" --mode "$mode" --camera-generation "$generation" \
  --require-cover --require-stale
E=docs/evidence/2026-12-04-zed-gen3-launcher
python3 "$E/score.py" "$bag" --mode "$mode" --generation "$generation" \
  --odometry "$VO" --windows "$E/windows.json"
```

The VIO recorder inherited an ignored SIGINT and also recorded a later
stationary VO session. The VIO analysis explicitly selects its camera
generation. The recorder was finalized with SIGTERM and its durable metadata
was checked. [Private launcher procedure](../../zed-gen3-bench.md)
