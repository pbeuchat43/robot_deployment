# ZED 2i GEN_3 launcher qualification on Jah

Camera-only Off has existing normal-launcher evidence. VO and VIO on this
branch are bench candidates. SDK 5.6.0 previously identified visual loss on
all 266 binocular-dark pairs in the saved recording. Both modes regained
visual support 267 ms after clearing began. The live launcher still needs the
checks below. [Replay evidence](evidence/2026-12-03-zed-usb/gen3-comparison.md)

## Stage a private release

Use the enrolled ZED 2i, a private site and a new installation root, data root,
ROS domain and media ports. Reserve Jah using the same lock as the earlier
[bench procedure](evidence/2026-12-03-zed-usb/bench.md). Check disk space for
both the build and lossless ROS recording. Preserve the active release and
manager. Run the following in the reserved shell. Set `DEP`, `CAM` and `VO`
to the three clean feature checkouts, `R` to a new private working directory
and `site` to its enrolled site file. Match both component HEADs to
`DEP/sources.json`. Use a site-specific free ROS domain in place of 88 when
needed. Keep this descriptor open for the session.

```bash
set -eo pipefail
umask 077
exec 9>/tmp/dream-runtime-verification.lock
flock -n 9
```

Use the enrolled serial, calibration and USB paths. Set `camera_profiles` to
`{zed: zed-720p30-neural-gpu}`, `visual_odometry` to
`{enabled: true, backend: docker, zed_gen3_bench: true}` and `ros` to
`{namespace: zed_usb_bench, domain_id: 88}`. Keep `management.start: false`.
Set `storage.installation_root` to `$R/installation` and `storage.data_root` to
`$R/data` using absolute paths in the site. Stage the pinned
`positional_tracking_2.3.model2` and any host-optimized tracking engine
alongside the existing depth model, engine and enrolled calibration as in the
[ZED installation instructions](configuration.md). The dedicated ZED site
runs the odometry adapter in the host ROS environment. The backend setting
selects Isaac packaging for sites with eligible Isaac cameras.

```bash
cd "$DEP"
python3 tools/bootstrap.py --destination "$R/bootstrap"
operator=("$R/bootstrap/venv/bin/python" -m robot_deployment.cli)
"${operator[@]}" install --site "$site" --release-id gen3-bench --stage-only
C="$R/installation/releases/gen3-bench"
source /opt/ros/jazzy/setup.bash
source "$C/ros/install/setup.bash"
export LD_LIBRARY_PATH="$C/sdk/zed/lib:${LD_LIBRARY_PATH:-}"
export ROS_DOMAIN_ID=88 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS2CLI_DISABLE_DAEMON=1
export FASTRTPS_DEFAULT_PROFILES_FILE="$C/ros/install/share/rgbd_camera/fastdds_local_frames.xml"
mkdir -p "$R/data/work"
"$C/venv/bin/python" "$DEP/tools/render_profile.py" --site "$site" --release "$C" \
  --definitions "$DEP" --output "$R/runtime.json"
"$C/venv/bin/python" -m robot_runtime.manager --profile "$R/runtime.json" \
  --state "$R/data/runtime" >"$R/manager.log" 2>&1 &
manager=$!
runtime() { "$C/venv/bin/lucid_conduct" runtime "$@" --site "$site"; }
```

Use the published exact commits, or supply the same private
`--source-cache` to bootstrap and install. Check the host package plan using
the [ordinary installation procedure](operations.md) when host dependencies
differ. In the reserved release run the camera contract checks, adapter tests
and selector/staging tests before starting the camera.

```bash
colcon --log-base "$R/test-log" build --base-paths "$CAM/rgbd_camera" \
  --build-base "$R/test-build" --install-base "$R/test-install" --merge-install \
  --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DRGBD_CAMERA_ENABLE_OAK=OFF -DRGBD_CAMERA_ENABLE_REALSENSE=OFF -DRGBD_CAMERA_ENABLE_ZED=ON \
  "-DZED_DIR=$C/sdk/zed" -DCUDAToolkit_ROOT=/usr/local/cuda-13.2
LD_LIBRARY_PATH="$C/sdk/zed/lib:${LD_LIBRARY_PATH:-}" \
  ctest --test-dir "$R/test-build/rgbd_camera" --output-on-failure --no-tests=error
/usr/bin/python3 -m pytest -q "$VO/zed_odometry_adapter/test/test_tracking.py"
"$C/venv/bin/python" -m unittest discover -s "$DEP/tests" -p 'test_configuration.py'
"$C/venv/bin/python" -m unittest discover -s "$DEP/tests" -p 'test_zed.py'
```

## Record each mode and its recovery

Start `zed-camera` first. Check RGB-D and verify zero publishers for
`odometry/outcome` and `odometry/estimate`. Stop perception and wait for
ownership to clear. Repeat the following for `vo` and `vio` using a fresh bag
directory each time. Keep only short, disk-budgeted RGB-D bags. The original
guided stereo/IMU SVO recordings are archived separately.

```bash
mode=vio
ns=/zed_usb_bench
bag="$R/$mode-cover"
ros2 bag record -s mcap -o "$bag" "$ns/camera/frames" "$ns/camera/zed_tracking_sample" \
  "$ns/camera/status" "$ns/odometry/outcome" "$ns/odometry/status" >"$bag.log" 2>&1 &
recorder=$!
runtime start perception --mode "zed-camera-$mode"
ros2 topic info -v "$ns/odometry/outcome"
ros2 topic info -v "$ns/odometry/status"
```

Verify one public outcome publisher and one health publisher. Wait for
`tracking` and recording on all five topics. Keep the camera stationary in a
textured scene for 5 s, cover both lenses for 3 s, then uncover and hold 5 s.
Record the operator cue times and find the actual dark/clear frames from the
recorded left image. Score time to declared loss and recovery against those
frames. Repeat the measured 34 cm slide on a separate run and record the
direction and quality of the yaw reference. Use the first recovered anchor
only as an origin for subsequent increments.

Exercise expiry in a separate stationary interval. On the isolated bench
identify the exact camera container PID from this run, confirm its command and
ROS namespace, and pause just that container for about one second while the
adapter and recorder continue. Resume it immediately. Also check subscriber
expiry after stopping the entire perception unit, when its heartbeat stops.
A total shutdown can leave the final capture as the only expiry evidence.

```bash
runtime stop perception
kill -INT "$recorder"
wait "$recorder"
ros2 bag info "$bag"
python3 "$DEP/tests/audit_gen3_bag.py" "$bag" --mode "$mode" --require-cover --require-stale
```

The audit checks every captured outcome against its RGB-D frame and owner
sample, exact pose time, quality, freshness and continuity. Missing recorder
joins are reported explicitly. Repeat the mode with a new bag and confirm new
camera **and** estimator generations. Report delivered Hz, camera counter
deltas, sequence gaps, publish age, stationary drift, measured-motion error,
recovery time and anchor behavior. Keep raw measurements private. Preserve
capture and receive times so DDS loss and tracking loss can be distinguished.

Finally repeat each candidate under `zed-both-vo` and `zed-both-vio`.
Start video and recording through the same private CLI, connect a decoding
viewer to the private video gateway, and check detector counters, decoded frames,
recording readback, public tracking and capture generation before and after
viewer attach/detach. Reuse the [viewer procedure](launch.md#reference-viewer)
and [recording checks](recording.md). Stop recording, video and perception,
then terminate and wait for the private manager.

```bash
runtime start perception --mode zed-both-vio
runtime start video
runtime start recording --outputs rgb annotated depth --overlay combined
# Connect the private viewer, exercise the workload, and collect observations.
runtime stop recording
runtime stop video
runtime stop perception
kill -TERM "$manager"
wait "$manager"
```

Promote each mode only after the installed run and recording support its
claims. A measured vehicle mount, car dynamics and driving performance require
additional evidence.
