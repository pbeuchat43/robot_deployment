# Reproduce the ZED USB bench on Jah

Use the feature branch of this repository, the camera revision pinned in its `sources.json`, and visual_odometry `cb88983e3de411d645a1251af78aef1fca37c729`. Set `DEP`, `CAM` and `VO` to their absolute checkout paths on Jah. These commands reuse the existing private ZED release and the November native Isaac dependencies. For a host without that underlay, the deployment operations guide describes the ZED SDK resources, device enrollment and candidate installation. The live diagnostic overlay is the November build of the published stereo patch. [Installation and maintenance](../../operations.md) · [Stereo overlay and build identity](../2026-11-24-zed-live-isaac/README.md) · [Isaac dependency installation](https://github.com/pbeuchat43/visual_odometry/blob/cb88983e3de411d645a1251af78aef1fca37c729/docs/installation.md)

## Private release and normal launcher

Inspect device owners, selected release, free disk and ROS domains before reserving the bench. Confirm that the enrolled camera's sensor USB node is writable by the bench account. On this plug-in the operator granted a scoped ACL to its USB and hidraw nodes. Re-resolve the nodes after re-enumeration. Use a private writable SDK session for all live opens.

```bash
set -eo pipefail
umask 077
E="$HOME/.local/state/robot-experiments"
B=$(readlink -e "$E/zed-premerge-20261124/zed/installation/current")
R=$(mktemp -d "$E/zed-usb-bench.XXXXXXXX")
C="$R/candidate"
A="$DEP/docs/evidence/2026-12-03-zed-usb"
exec 9>/tmp/dream-runtime-verification.lock
flock -n 9
mkdir -p "$C/ros" "$C/build"
for part in av-native venv sdk models zed-native; do ln -s "$B/$part" "$C/$part"; done
cp -a "$B/ros/install" "$C/ros/install"
cp -a "$B/build/zed-session" "$C/build/"
source /opt/ros/jazzy/setup.bash
source "$B/ros/install/local_setup.bash"
colcon --log-base "$R/colcon-log" build --base-paths "$CAM/rgbd_camera" \
  --packages-select rgbd_camera --build-base "$R/colcon-build" \
  --install-base "$C/ros/install" --merge-install --cmake-args \
  -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON -DRGBD_CAMERA_ENABLE_OAK=OFF \
  -DRGBD_CAMERA_ENABLE_REALSENSE=OFF -DRGBD_CAMERA_ENABLE_ZED=ON \
  "-DZED_DIR=$C/sdk/zed" -DCUDAToolkit_ROOT=/usr/local/cuda-13.2
source "$C/ros/install/local_setup.bash"
export PYTHONPATH="$DEP/src:${PYTHONPATH:-}"
export LD_LIBRARY_PATH="$C/ros/install/lib:$C/sdk/zed/lib:${LD_LIBRARY_PATH:-}"
ctest --test-dir "$R/colcon-build/rgbd_camera" --output-on-failure
"$C/venv/bin/python" "$DEP/docs/evidence/2026-11-25-perception-placement/bench/qualify_zed_site.py" \
  "$E/perception-placement-20261125/zed-site.json" "$R/enrolled.json"
"$C/venv/bin/python" "$DEP/tests/integration_zed_off.py" --release "$C" \
  --site "$R/enrolled.json" --definitions "$DEP" --camera-tools "$CAM/tools" \
  --domain 88 --seconds 15 --output "$R/off"
```

The fixture creates a private manager, data root and site. It uses the installed CLI's ordinary `lucid_conduct runtime start perception --mode zed-camera` path twice, waiting for full release between starts. The site selects `zed_2i` and `camera_profiles.zed=zed-720p30-neural-gpu`. Setting odometry enabled in this test exercises the admission rule. The saved profile still lists only the camera and detector modes for ZED. See `off/results.json` for individual topic counts and counter deltas. The staged release was built from the same production camera sources as the final feature pin. Later camera commits added standalone bench tools and their documentation. This session reused the SDK and native dependencies and did not repeat the full system installer.

## Capture, read back, and inspect exposure

Set `SDK=$C/sdk/zed`, `ROS_INSTALL=$C/ros/install`, `ZED_DIR=$C/build/zed-session` and build the two executables as in the camera verification guide. Use a new directory for that guide's `TRIAL`. Keep one reservation for the session. When following the guide inside this shell, skip its nested lock commands and use `$R/probes` as the guide's `TRIAL`. Run the fixed 25/75 percent tests first. Never reuse an output directory. [Probe build and audits](https://github.com/pbeuchat43/rgbd_camera/blob/b428b1de8f7be8620e55a2c1572c1c628f4219aa/docs/verification.md)

```bash
export SDK="$C/sdk/zed" ROS_INSTALL="$C/ros/install" ZED_DIR="$C/build/zed-session"
PROBE="$R/probes/probe"
# Set the private SDK home for probe processes only. Isaac resolves its dependencies from the real home.
probe() { env HOME="$ZED_DIR" "$PROBE" "$@"; }
SETTINGS="$ZED_DIR/settings"
# Run separately and cue the operator only after CAPTURING is printed.
probe "$R/guided-34cm" "$SETTINGS" live auto 2250
probe "$R/cover-light" "$SETTINGS" live auto 1500
probe "$R/light-paced" "$SETTINGS" live-metadata auto 12000
# In a second shell, after light restoration and a settled hold:
# touch /absolute/path/to/this/run/light-paced/stop

for clip in guided-34cm cover-light; do
  probe "$R/decoded-$clip" "$SETTINGS" replay "$R/$clip/stereo.svo2" 0
  python3 "$CAM/tools/audit_zed_timing.py" "$R/$clip" "$R/decoded-$clip" > "$R/audit-$clip.json"
done
```

Allow at least 6 GB for an acquisition set of this length and additional working space for ROS bags. For motion, keep a textured scene fixed and hold at the first mark, slide left to the measured 340 mm mark, hold, turn clockwise at that mark, hold, reverse the turn, then slide back. For recovery, hold the camera stationary, cover the left lens, uncover, cover both lenses, uncover, then hold. Keep the lighting change separate. For a new recovery trial, allow a longer clear tail than the 41 frames retained here. Private `session.txt`, factory calibration, capture and IMU ledgers belong with each SVO. For the optional MCU test, repeat the camera guide's instrumented open in a second empty directory. Its register counters and calibrated SDK samples remain separate evidence streams. The first historical `mcu-async-1/mcu-reports.csv` had the same eleven columns as the reopen trial but lacked a header. To audit that specific file, prefix it with the first line of `mcu-reopen/mcu-reports.csv` and pass the result to `audit_zed_mcu.py`. New captures include the header.

## Isaac with same-host large-frame DDS

In the same reserved shell, source the private native ROS dependency environment. The two launchers inherit the matching DDS profile on both ends. Domain 90 is for live diagnostics and 89 for replay. Both must be free.

```bash
source "$E/perception-placement-20261125/zed-isaac/env.sh"
source "$C/ros/install/local_setup.bash"
export FASTRTPS_DEFAULT_PROFILES_FILE="$C/ros/install/share/rgbd_camera/fastdds_local_frames.xml"
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
export ROS2CLI_DISABLE_DAEMON=1 ROS_DOMAIN_ID=90
unset ROS_LOCALHOST_ONLY ROS_STATIC_PEERS
sha256sum "$FASTRTPS_DEFAULT_PROFILES_FILE"
for mode in vo vio; do
  python3 "$A/live_isaac.py" --release "$C" --prior "$E/zed-isaac-live-20261124" \
    --site "$R/enrolled.json" --mode "$mode" --output "$R/diagnostic-$mode"
  python3 "$A/read_bag.py" "$R/diagnostic-$mode"
done
tool="$VO/tools/zed_svo_compare"
cmake -S "$tool" -B "$R/replay-build" -DCMAKE_BUILD_TYPE=Release \
  "-DZED_ROOT=$SDK" -DCUDAToolkit_ROOT=/usr/local/cuda
cmake --build "$R/replay-build" -j2
export ROS_DOMAIN_ID=89
for clip in guided-34cm cover-light; do
  for mode in vo vio; do
    python3 "$tool/run.py" --estimator isaac --mode "$mode" --domain 89 --rate 0.75 \
      --svo "$R/$clip/stereo.svo2" --settings "$SETTINGS" --sdk-root "$SDK" \
      --binary "$R/replay-build/zed_svo_replay" --output "$R/$clip-isaac-$mode"
  done
done
python3 "$A/score.py" "$R" "$tool"
flock -u 9
```

The score windows in `score.py` are specific to these recorded operator takes. Select windows from the physical motion and the independent pixel and gyro evidence before scoring a new take. Pose coordinates use the left-camera origin, with forward +X, left +Y and up +Z. The recorder's original images and bag metadata, plus the companion ledgers, are required for a full readback. When replaying the archived takes on Jah, first restore them to a private directory with adequate space and verify the archive manifest. The original field recordings and the two live MCAPs are private workstation artifacts. Calibration, audit ledgers and earlier short probe recordings also remain in the private Jah experiment directory.

## GEN_3 comparison on the archived December takes

The [GEN_3 results](gen3-comparison.md) use the same November detailed-status executable for both SDK modes. Its private source patch on Jah only adds a call to `getPositionalTrackingStatus()` and a timestamped CSV. The stock executable writes only the top-level state. The executable SHA-256 is `37ae6a83704d64c58c0a3c2da55bc6227ccfa172d2c27fdf802ffa4821b5e139`. The patch SHA-256 is `f6b8d1205808b923f191595d6e6fe0fc7302e09d18f8290637a5961b2a8b581a`.

Use the same isolated dependency environment and reservation as above. Set `R` to the December experiment directory on Jah and `D` to a new private directory. Stage the two archived SVOs under `$D/input/{guided-34cm,cover-light}/stereo.svo2` and verify their hashes against the corresponding original audit JSON. The raw ledgers and existing Isaac run directories stay in `R`.

```bash
O="$E/zed-motion-20261124-234146-tTmv/odometry"
source "$E/perception-placement-20261125/zed-isaac/env.sh"
cp -a "$R/candidate/build/zed-session" "$D/sdk"
mkdir -m 700 "$D/home"
export ROS_DOMAIN_ID=89 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
for clip in cover-light guided-34cm; do
  ln -s "$R/$clip" "$D/$clip"
  ln -s "$R/audit-$clip.json" "$D/audit-$clip.json"
  for mode in vo vio; do
    ln -s "$R/$clip-isaac-$mode" "$D/$clip-isaac-$mode"
    env HOME="$D/home" python3 "$R/vo-src/tools/zed_svo_compare/run.py" \
      --estimator zed --mode "$mode" --svo "$D/input/$clip/stereo.svo2" \
      --settings "$D/sdk/settings" --sdk-root "$D/sdk" \
      --binary "$O/build/zed_svo_replay" --output "$D/$clip-zed-$mode" --rate 0.75
  done
done
python3 "$A/score.py" "$D" "$R/vo-src/tools/zed_svo_compare" --estimator zed
python3 "$A/score.py" "$D" "$R/vo-src/tools/zed_svo_compare" --estimator isaac
python3 "$A/plot_cover.py" "$D" "$R/vo-src/tools/zed_svo_compare" "$D/cover-comparison.png"
```

The SDK reads the SVO sequentially without wall-clock pacing. The existing Isaac jobs replayed at 0.75×. All scoring uses recorded capture time.
