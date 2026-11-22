# Everyday installation on Jah

Jah runs `r20261123-web-cli` for the `poi` account, with deployment
`0.1.0.dev10` at `2f5d7e9` and runtime `0.1.0.dev30` at `efeb755`.
On 23 November 2026 the installed CLI passed its integrity check. The dashboard
and video page responded over HTTPS from the laptop, and the browser status API
reported fresh data for the selected profile. Perception, video and recording
were stopped. The [15 November OAK investigation](evidence/2026-11-15-everyday-vio-oak/README.md)
records the earlier camera trials.

Both camera profiles are 720p30. The installed odometry backend is Docker,
with Off / VO / VIO available across 24 camera/model/odometry modes. Odometry
defaults to Off unless explicitly selected. Physical calibration, accuracy under
motion and vehicle acceptance remain separate work.
The [USB-only RP2040-Zero check](evidence/2026-11-15-rc-bare-pico/README.md)
verified its existing RC firmware and retained the exact identities privately.
The everyday vehicle unit remains unprovisioned; the bench profile still needs
vehicle-specific wiring and physical qualification.

## Daily use

Open a new Bash/SSH session. The normal command and Bash completion are installed;
the optional `lucid` alias is not enabled. Inspect the installation without
starting a camera:

```bash
lucid_conduct web status
lucid_conduct info installation
lucid_conduct doctor
lucid_conduct runtime catalog
lucid_conduct runtime status --fresh
```

`web status` prints the dashboard and viewer URLs, HTTPS and manager freshness,
and both services' startup and running states. Replace `status` with `start`,
`stop` or `restart` to control browser access.
`info installation` shows the selected release and build identities.
`lucid_conduct` prints readable output by default. Add `--json` for scripts.

To start OAK-D with both detectors, VIO and video:

```bash
lucid_conduct runtime start perception --mode oak-both-vio
lucid_conduct runtime start video
```

Open [the viewer](https://192.168.0.34:8443/video), unlock with the existing
passphrase and connect video after the source reports streaming. The certificate
and passphrase are preserved. Cones, COCO and Combined are selectable overlays;
reconnect video after changing the overlay. The current reference viewer uses a
640 by 480 video rendition; this does not change the 720p capture profile.
To change the camera, use
`lucid_conduct runtime restart perception --mode d455-both-vio` after stopping
recording and video. Use the catalog for other combinations; for example,
`oak-both` selects Off and `oak-both-vo` selects VO.

Record an event explicitly while perception is running:

```bash
lucid_conduct runtime start recording --outputs rgb annotated depth --overlay combined
lucid_conduct runtime stop recording
```

Wait for recording finalization before stopping perception. Recording produces
segmented MP4 files with frame indexes in the managed data root; see
[recording](recording.md) for retention and export commands. The selected site
uses a 10 GB recording budget, a 4 GB free-space reserve and 30-second segments.

Lifecycle commands return an accepted operation. Check
`lucid_conduct runtime operation REQUEST_ID` and fresh status for completion.
When finished, disconnect the viewer and stop the workloads:

```bash
lucid_conduct runtime stop recording
lucid_conduct runtime stop video
lucid_conduct runtime stop perception
lucid_conduct runtime status --fresh
```

After a successful stop, status can retain the previous run as `exited`, with
`stop_phase: complete`, an inactive supervisor and an empty process list.
The `jah` suffix is the site's runtime namespace. `robot-manager-jah.service`
supervises workloads, and `robot-web-jah.service` serves the browser.
Both are enabled and the `poi` account has lingering enabled for boot startup.
For manager recovery, inspect `systemctl --user status robot-manager-jah.service`
and `journalctl --user -u robot-manager-jah.service`.

## Permanent paths

All paths below are relative to `/home/poi` on Jah.

| Purpose | Path |
| --- | --- |
| Selected release | `.local/share/robot_deployment/current` |
| Release directory | `.local/share/robot_deployment/releases/r20261123-web-cli` |
| Installation cache | `.local/share/robot_deployment/cache` |
| Installation records and managed site | `.local/state/robot_deployment/deployment` |
| Runtime state and run history | `.local/state/robot_deployment/runtime` |
| Private site, CLI context, shell integration and secrets | `.config/robot_deployment` |
| Student workspace | `robot_ws` |
| Matching bootstrap | `.local/share/robot_bootstrap/2f5d7e9` |

The normal command resolves through `current`. Release artifacts contain absolute
paths and must not be moved. Use [installation and maintenance](operations.md)
for upgrades and new builds. Keep credentials and site configuration private.
The installation record and the release's `sources.json` retain exact build
identities. The deployment checkout is in `.local/share/robot_deployment_sources/2f5d7e9`.

## Recovery and historical installations

The retained predecessor is [`r20261116-cli-output-v2`](evidence/2026-11-16-cli-output/README.md).
Its release integrity passed before the 23 November switch.
To recover by rebuilding, follow the [installation guide](operations.md).

The 15 November experiments used separate private installation and state roots.
Their source identities and measurements are recorded in the
[OAK follow-up](evidence/2026-11-15-everyday-vio-oak/README.md).

The [4 November installation](evidence/2026-11-04-everyday/README.md) was
retired on 15 November. Shared ROS/CUDA/JetPack
packages and independent source repositories remain outside this application
release. The cone ONNX weights still use the pinned `oakd_gpu_cone_detector`
artifact source; that legacy detector is not built or installed.
