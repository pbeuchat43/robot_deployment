# Deployment configuration and prepared perception

The installed `robot_deployment` package includes definitions under
`<environment>/share/robot_deployment`. An explicit definition root can be used
for a reviewed custom composition. References inside definitions are relative
to that root, with symlink resolution checked against it. Formats are version 1;
unknown keys, duplicate YAML keys, aliases and unsupported versions are rejected.

- `platforms/` declares the selected host family and video encoder. The Nano
  software encoder and fresh Nano/NX installs still need hardware qualification.
- `robot_models/` owns geometry, supported roles and the mounting/optical frame
  tree. The supplied example dimensions and transforms are **illustrative**,
  not a calibration of the existing car. Axes are x forward, y left, z up;
  the camera optical frame is x right, y down, z forward.
- `compositions/` selects the source lock, hardware variants, model descriptors,
  installed integrations and explicitly delegated parameters.
- `parameters/` supplies startup values for named nodes. A parameter has one
  default authority. Component bounds apply after workload requests are admitted.
- [site.example.yaml](../config/site.example.yaml) is a private host example.
  It contains account, paths, credential references, networking and allowed
  choices. It cannot override component revisions or individual engine paths.

The OAK-D and D455 configurations provide eight camera/model modes, including
camera-only modes, both individual overlays and the combined overlay.
The selected site camera determines the default mode;
both models are enabled by default. A missing camera device ID requests exactly
one compatible device from the chosen provider. Ambiguity remains a provider
error; enumeration order is never a selector. An explicit session identity can
be declared under `hardware.front_camera.device_ids`, keyed by variant. An OAK
identity does not constrain D455 mode. Serial observations never update this file.
Camera replacement requires a new perception run; reconnect is not automatic.

Select `hardware.front_camera.variant: zed_2i` to build the optional SDK and
admit ZED modes. Keep the OAK-D and D455 profile entries for a mixed site or
declare only the `zed` entry in `camera_profiles` for a dedicated ZED site.
Only declared, compatible camera families appear in the catalog and have
their SDK built. Set the quoted decimal
`device_ids.zed_2i` serial, `zed_video_usb_serial`, `zed_video_usb_port`, and
`zed_resources` in the private site. The SDK serial identifies the sensor
controller. The video USB function has a separate serial that can be generic,
so deployment also uses the enrolled SuperSpeed port. A ZED camera replacement
or port change requires a new release with matching offline assets and permissions.

Profiles declare the outputs and timestamp events admitted together. The ZED
profiles supply rectified-left colour and registered depth at 1280×720 and
30 Hz. ZED has camera-only and Lucid cone, COCO 80 and dual-model modes.
`camera_profiles.zed` defaults to `zed-720p30-neural-gpu`.
`zed-720p30-neural-light-gpu` selects the alternative GPU model. The
`zed-720p30-neural-light-pva-experimental` and
`zed-720p60-neural-gpu-capped30-experimental` choices are for experiments.
Ordinary sites offer Odometry Off for ZED. On a private 720p30 NEURAL/GPU
site, `visual_odometry.zed_gen3_bench: true` with `enabled: true` additionally
offers SDK GEN_3 VO/VIO. Standard Lucid detectors can run in these modes.
SDK object-tracking presets use Odometry Off. The bench uses the SDK stereo-pair
event, with unknown per-eye midpoints, and a capture-keyed tracking outcome.
The dedicated ZED site fits within the runtime catalog. On mixed sites the
existing 40-mode maximum applies across all camera and SDK detection presets.
Both opt-in modes have live motion, loss and recovery measurements. Consumers
must expire stale outcomes and start a new visual increment chain after loss.
[Qualification procedure](zed-gen3-bench.md) ·
[Jah results and measured workload rates](evidence/2026-12-04-zed-gen3-launcher/README.md)

`zed_detection_presets: true` adds experimental tracking to the catalog.
Lucid + ZED tracking runs the same Lucid model(s), then exchanges exact-grab
boxes with the one camera owner. Set `zed_onnx_models` to opt in to individual
models for ZED ONNX + tracking. It runs one model inside the SDK and publishes
tracks. Its run offers the RGB viewer and RGB/depth
recording, with no common detection stream or annotated recording.
Tracking status exposes whether internal SDK positional processing is active.

The startup-only camera `timestamp_policy` defaults to `recover`: inadmissible
SDK clock estimates are dropped and counted, while mapping discontinuities hold
publication until the clock is stable and start a new camera/VIO generation.
Capture remains open during this recovery. `strict` makes timestamp faults
terminal for diagnosis. Neither policy changes acquisition timestamps. Clock
recovery requires the coordinated camera 0.5 / interfaces 0.3 and VIO 0.2 builds;
rebuild every ROS consumer when updating the pinned camera interfaces.

The site `recording` mapping owns output location, managed history budget,
filesystem reserve, FPS ceiling, bitrates, segment duration and fixed depth
visualization range. Defaults and lifecycle semantics are in [recording.md](recording.md).
The sample site selects the explicit 720p30 camera profiles; existing profiles
remain available. Recording never changes the shared acquisition configuration.

An optional student workspace can provide `config/requests.yaml`. For the
supplied composition the only allowed key is `cones_score_threshold`, numeric
0.30–0.90, targeting the namespaced cone detector at startup. Missing requests
retain 0.50; unknown keys, booleans, nonfinite numbers and out-of-range values
fail preparation. To delegate another parameter, edit the trusted composition
and provide a default. Student-owned algorithm configuration stays in that
project. No policy implementation or recursive override merging is supplied.

Start and Restart call the deployment preparer through runtime's profile-owned
preparation interface. It reads each source once, validates final values, checks
installed model hashes, then writes effective node parameters, ROS parameter
JSON (also valid YAML), geometry and input provenance into a private candidate.
Runtime copies and verifies the candidate before changing lifecycle state. The
launcher reads only this accepted snapshot, supplied through neutral runtime run
context. Editing a request afterward cannot change the in-progress run. Runtime
associates the frozen reference with the run ID; credential contents are never
read by this path.

Student request and camera session identity changes may be prepared at the next
start/restart. Edit the managed site at `<data_root>/deployment/site.json` for
session identity changes; it is the live preparation input after selection.
Installed baseline parameter files are part of the verified release. Change those
defaults in the trusted definition source and stage a new release; do not edit
files under `releases/` in place. Changes to the site network, runtime structure,
definitions or source lock require a new release and stopped maintenance. Profile
generation derives SDK, ROS, Python, native video and model paths from one
release root, and validates through `robot_runtime.profile`.

The old JSON deployment example and historical evidence describe the preceding
integration. New tools use the YAML site schema. The tools under `tools/` are
thin adapters to the installed package, and no longer launch directly from
mutable legacy site JSON. Install the package into the intended Python
environment before using them.
