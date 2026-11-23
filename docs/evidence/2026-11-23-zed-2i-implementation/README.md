# ZED 2i implementation verification on Jah

This campaign used the borrowed USB 3 ZED 2i on the Orin NX in its existing 15 W
configuration. The normal management services stayed separate from the private
release, ROS domains, source caches and test processes. The [design](../../design/2026-11-23-zed-2i.md)
and [earlier SDK characterization](../2026-11-23-zed-2i/README.md) describe the
unit, calibration and source clock. Device identities and recordings remain private.

## Sustained results, 23–24 November

The installed ZED worked with both Lucid detectors, a decoding viewer and
three finalized recording tracks for 900 measured seconds per GPU profile.
**Neither profile met the 29 Hz reference** used for OAK-D and D455 on Jah.
Keep NEURAL GPU as the default. NEURAL_LIGHT GPU is a selectable option
when lower result age matters. PVA and the tracking presets have their own
measured limits below. Public ZED odometry remains Off.

Subsequent tests measured both detectors with media off, then isolated the
cost of three-track recording and a decoding viewer.
[Installed checks and latency comparisons](../2026-11-24-zed-latency/README.md)

| 720p30 profile | Cone / COCO Hz | Cone / COCO p95 age, ms | Decoded viewer frames gained | Peak RAM, MiB | Peak temperature, °C |
| --- | ---: | ---: | ---: | ---: | ---: |
| NEURAL GPU | 25.54 / 25.54 | 93.77 / 98.23 | 23,202 | 3,569 | 79.91 |
| NEURAL_LIGHT GPU | 24.72 / 24.72 | 79.74 / 73.33 | 22,468 | 3,262 | 70.69 |

Age runs from the matched UVC event to the external detection observer.
These runs do not establish physical camera-to-display latency. The two
profiles ran sequentially on the same host with separately built TensorRT
engines. Earlier camera and deployment pins in the NEURAL run
are identified below. The differences are observations of the tested releases.
[NEURAL counters](neural-installed.json) · [NEURAL_LIGHT counters](neural-light-installed.json)

## Camera-only delivery

The independent ROS observer validated packed BGR, little-endian optical-Z
millimetres, calibration, matching left/depth sequence and timestamp, fixed
clock mapping and zero exposure fields. Each measurement includes roughly
36 seconds from the first received frame. Observer age starts at the matched
monotonic UVC timestamp and ends in the Python subscription callback.
[Numeric results](camera-only.json)

| SDK mode and native capture | External Hz | Age p50 / p95 / p99, ms | Valid depth in first sampled frame |
| --- | ---: | ---: | ---: |
| NEURAL, GPU, 30 Hz | 29.86 | 73.2 / 74.5 / 75.1 | 78.8% |
| NEURAL_LIGHT, GPU, 30 Hz | 29.86 | 60.8 / 62.2 / 63.1 | 71.2% |
| NEURAL, GPU, 60 Hz capped at 30 | 29.82 | 68.1 / 76.9 / 78.4 | 78.7% |
| NEURAL_LIGHT, PVA, 30 Hz | 20.03 | 113.2 / 129.5 / 130.3 | 68.2% |

The scene had no surveyed reference for these four runs. The percentages
describe individual frames. Each completed run crossed a 32-bit UVC PTS wrap
in one capture generation, with zero pair rejections or clock discontinuities.
The reports retain source gaps, unmatched grabs, observer loss and SDK drop
counts. At 60 Hz the SDK count includes native images skipped while capping
compute. Neither that count nor a gap in a subscriber's sequence uniquely
identifies a lost USB exposure. The SDK reacquired the same serial on each
explicit start and restored the original sensor controller driver on close.

Earlier NEURAL_LIGHT GPU, 60 Hz GPU and PVA trials stopped on a cadence check.
In the instrumented failures the kernel sequence advanced by three while PTS
and kernel time both advanced two native periods (33.264 ms at 60 Hz, 66.774 ms
at 30 Hz). The corrected provider retains the kernel sequence, checks the PTS
interval against independent kernel elapsed time when cadence differs, and
counts these disagreements. Raw resets and ambiguous gaps still terminate the
session. The capped rerun counted 20 such transitions. Seven camera CTests
passed on Jah, including replay of the observed counter transition and an
inconsistent-clock rejection. The camera-only GPU 30 Hz measurements above
preceded the final cadence fix. The capped and PVA measurements used camera
`c1f63c21c6e325ad41afbb0d1f61e4a709ad6e80`.

## Recorded odometry

All four experimental estimator modes matched all 120 stationary and 720 turn
image stamps on the two private SVO2s. Heading at the clockwise hold ranged
from −41.58° to −41.73°. After the return it ranged from −0.54° to −0.75°.
The left optical centre moved during the hand rotation. Translation scale,
absolute orientation accuracy and physical exposure timing still require an
independent reference. The scripts, exact input checks, software pins,
initial failed trials and results belong to the odometry repository.
[Experiment and results in the collection checkout](../../../../visual_odometry/docs/zed-svo-comparison.md) (revision `0c02b45a3e60270ff175e699f42ce1c51938377b`).

## Other camera providers

An isolated all-provider build on Jah compiled ZED, DepthAI 3.12.1 and
librealsense 2.56.5 together using private copies of the two previously
installed SDK prefixes. All eight CTests passed, including RealSense geometry,
clock recovery and the ZED counter regression. The connected OAK-D passed the
repository's standalone live check with 120 frames, a slow external reader,
an unsuccessful second ownership claim and invalid-device selection. D455 was
disconnected for the duration. Its earlier 900-second hardware evidence is in
the [OAK/D455 release report](../2026-11-15-vio-release-qualification/README.md).

## Target and physical replug

The operator measured approximately 710–720 mm from the left lens to a flat
textured target square to the camera. Across 60 NEURAL/GPU frames the central
64×64 pixels contained 0% invalid depth. Median optical Z was 718 mm. Against
the 715 mm midpoint the median signed deviation was +3 mm and the p95 absolute
deviation was 7 mm. The reference uncertainty includes tape placement, lens
origin and target orientation. The single distance and image location limit the
accuracy claim.

In the first contention test an occupied SDK session disappeared from discovery
and the contender reported no matching camera. Checking the named-device lock
before enumeration corrected that diagnostic. With camera
`963032abffa73d78c318d164d3c79bc9fb89cebc`, the second owner reported busy
and the incumbent kept streaming. The operator then unplugged the ZED once.
Public terminal status (`CAMERA REBOOTING`) was observed 136 ms after sysfs
removal was observed. The ownership lock was available 9.90 s after the
error status. A separate attempt while absent reported no matching device.
On same-port replug, the loan setup needed a new scoped ACL for the
re-enumerated sensor controller. The original node stayed terminal and
published no new frames. Explicit restart produced a new generation and at
least 30 frames. Graceful shutdown restored the original usbhid binding.

Private summary SHA-256 values are
`ce4b6941456d8a790255d1362dc2cc1febd26df043e3ce45ccb0c7c4c0bde0df` for
the target measurement and first failed contention check, and
`d9a868d6ec11440ee4fedfd672dcb79c907b66a7b2b606d96588f8d8b499cd8a` for the
passing lifecycle run. The [operator fixture](../../../../rgbd_camera/tools/verify_zed_bench.py)
contains the checks.


## Detector choices

The default runs the existing Lucid TensorRT detector(s) on the admitted RGB-D
frame. Experimental Lucid detection plus SDK tracking ran both models once,
then held the grab for the results. Over a short 720p30 NEURAL trial it
delivered 14.82 RGB-D Hz. Both models returned 207 successful exact-frame SDK
batch joins and one timeout each. The cone output had two tracked IDs, with
blue and yellow cone labels. Forcing a 1 ms handoff deadline produced 212
timeouts per model and zero ingestions from late completions. A separate
empty-input trial yielded 166 successful empty batches per model.

The SDK-native presets ran one pinned ONNX model at a time. Cold camera launch
was interrupted before the SDK finished preparing the engines. Offline
preparation took 397 s for the cone model and 149 s for COCO on this host,
with timing-cache reuse and other build activity. After optimization, native
cone and COCO respectively produced 291 and 289 successful exact-frame SDK
joins. Native class, track ID, position, velocity and 3D box came through the
track interface. The SDK does not expose the full Lucid observation,
preprocessing and engine provenance required by CaptureDetections. SDK-native
modes therefore publish tracks, with predicted/unknown observations explicitly
marked. The short warm runs measured 24.26 and 24.16 Hz under the conditions in
the detector qualification. These rates describe separate tests from the
installed run with a viewer and recorder.

A separate 35-second camera-plus-both-TensorRT comparison kept SDK object
tracking off. NEURAL/GPU delivered 22.60 RGB-D Hz and each detector returned
791 exactly joined results. Cone/COCO p95 capture-to-completion age was
86.95/88.93 ms. NEURAL_LIGHT/GPU delivered 26.45 Hz and each detector returned
926 exactly joined results with p95 ages of 60.84/62.10 ms. A native video
build was active during both runs and CPU load differed. See the
[detector evidence in the collection checkout](../../../../rgbd_object_detector/docs/evidence/2026-11-23-zed-tracking/README.md)
for the complete conditions, model hashes, negative tests and cache timings.

## Installed NEURAL workload

A ZED-only private installation built both TensorRT detectors, the ROS stack,
native video and the event recorder. The normal select and identical rerun
succeeded with unchanged artifacts. Its first supervised hardware launch opened
the camera but the SDK threw a string-construction exception. Supplying only
a private writable `HOME` to the perception unit restored streaming in the
same stripped supervisor environment. Deployment now generates that setting for
ZED installations. The following NEURAL trial used the selected `cd03679`
installation with camera `c1f63c2` and precisely that one environment change.
[Measured data](neural-installed.json)

Both detectors ran for 900 measured seconds at 720p30 with public odometry Off,
a 640×480 decoding WebRTC viewer and RGB, depth and annotated recording. Cone /
COCO rates were **25.543 / 25.544 Hz**, below the 29 Hz reference. Respective
p50/p95/p99 acquisition-to-observer ages in milliseconds were
89.86/93.77/95.83 and 92.69/98.23/101.06. The functional checks passed. The
camera admitted 23,442 frames including warmup with zero pair rejections and
zero clock discontinuities. Kernel gaps, SDK skips and raw cadence disagreements
overlap and cannot be summed as independent dropped frames. Viewer decoded
frame growth was 23,202. The three recordings finalized 23,382 / 23,382 /
23,379 frames across 32 segments each. The validator decoded the first and
last segment of each track. Host RAM peaked at 3,569 MiB and the maximum reported temperature
was 79.91 °C. Cleanup checks found no errors.

A separate private CUDA diagnostic checked the hypothesis that the SDK and
Lucid TensorRT could be paying to switch between GPU contexts. At the normal
SDK default on device 0, `Camera::getCUDAContext()` returned the same handle
as the active CUDA runtime primary context. The investigation ended there.
The production provider retains its default SDK context configuration.

## Final installed NEURAL_LIGHT workload and selectors

The ordinary ZED-only installer built and selected deployment `7e77117`
with camera `e20545c`, detector `f060352` and runtime `af3c2b3`.
The catalog contained nine modes. An identical installer rerun preserved all
18 build-command records. Both selected native ONNX caches were verified
through the ordinary installation stage. The generated supervisor profile
supplied the private SDK session HOME. The 900-second run used the same public
outputs as the NEURAL trial. [Measured data](neural-light-installed.json)

The observer received 22,247 cone batches and 22,248 COCO batches. Cone/COCO
p50/p95/p99 ages were 64.89/79.74/82.26 ms and 62.83/73.33/80.66 ms
respectively. No sample exceeded 100 ms. Camera status showed zero pair
rejections and clock discontinuities. RGB, depth and annotated recording
finalized 22,564 / 22,565 / 22,563 frames in 32 segments each. Six
representative segments decoded. The viewer gained 22,468 decoded frames,
and shutdown checks passed.

Through the final installed launch selectors, both native cone ONNX tracking
and Lucid cone detection plus tracking published a new successful two-track
batch and stopped cleanly. Both reported private SDK GEN_3 positional
processing. Only the Lucid preset published common detector output. The
standalone ZED camera suite passed seven tests. The detector suite passed five,
runtime passed 202 Python and two recorder tests, and deployment passed 77
unit tests and two launch checks on Jah.

Physical evidence is limited to the single centre-depth reference, the
hand rotation and one unplug/replug. There is no optical latency reference,
distance/field accuracy sweep, scale or degraded-visibility validation, or
moving-vehicle qualification in this campaign.


## Final camera cleanup revision

After the sustained runs, a bounded negative test removed HOME from a private
copy of the supervised profile. SDK 5.6.0 threw after partially opening the
device and the sensor interface was left unbound on `e20545c`. A normal
installed start and stop from a bound state preserved usbhid. On Jah, destroying
the partial SDK camera before restoring the kernel binding allowed the same
vendor exception to unwind cleanly. Final camera commit
`80593c8460c87ef6a6144caf6d2528d08f26a799` also fails before opening USB
when HOME is absent and verifies the original driver through the selected
controller file descriptor. Deployment pins it at `8fbb537`.

The final camera build passed seven CTests. The missing-HOME check produced
the expected diagnostic without opening the hardware. A new NEURAL/GPU session
then delivered 302 validated frames in 10.23 seconds, with zero rejected pairs
and zero clock discontinuities. The sensor remained bound to usbhid after both
cases. The two sustained runs and installed tracking checks above retain their
original tested revisions. The full installer and 900-second trials were not
repeated for this startup/shutdown correction.

The private installation integrity checks passed. Both temporary management
units were removed, Jah's original management remained active, the test
processes released the camera, and the shared hardware reservation was released.
