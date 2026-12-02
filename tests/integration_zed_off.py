#!/usr/bin/env python3
"""Exercise a private ZED camera-only release through the normal runtime CLI twice."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import rclpy
from robot_deployment.configuration import load
from robot_deployment.profile import build_profile


def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('site', 'release', 'definitions', 'camera-tools', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--domain', required=True, type=int, choices=range(1, 102), metavar='1..101')
    parser.add_argument('--seconds', type=int, default=12)
    args = parser.parse_args()
    os.umask(0o077)
    if not 3 <= args.seconds <= 120:
        parser.error('choose a measurement duration between 3 and 120 seconds')
    sys.path.insert(0, str(args.camera_tools.resolve()))
    from verify_zed import ZedObserver
    from verify_hardware import percentile, require
    output = args.output.resolve()
    output.mkdir(mode=0o700)
    release = args.release.resolve()
    cli = str(release / 'venv/bin/lucid_conduct')
    private = Path(tempfile.mkdtemp(prefix='zed-off-'))
    site = json.loads(args.site.read_text())
    require(site['hardware']['front_camera']['variant'] == 'zed_2i', 'select a ZED site')
    site['storage']['data_root'] = str(private)
    site['ros'] = dict(domain_id=args.domain, namespace='zed_usb_bench')
    site['runtime_namespace'] = 'zed_usb_bench'
    site['management']['start'] = False
    # Exercise the eligibility gate even when the operator asks for odometry.
    site['visual_odometry']['enabled'] = True
    (private/'work').mkdir()
    site_path = output / 'site.json'
    save(site_path, site)
    graph = load(site_path, args.definitions)
    profile_path = output/'runtime.json'
    profile = build_profile(graph, site_path, release, profile_path)
    save(profile_path, profile)
    modes = [m['id'] for m in next(u for u in profile['units'] if u['id'] == 'perception')['launch_modes']]
    require('zed-camera' in modes and not any(m.endswith(('-vo','-vio')) for m in modes if m.startswith('zed-')),
            'ZED mode admission changed')
    os.environ.update(ROS_DOMAIN_ID=str(args.domain), RMW_IMPLEMENTATION='rmw_fastrtps_cpp',
                      ROS_AUTOMATIC_DISCOVERY_RANGE='LOCALHOST', ROS2CLI_DISABLE_DAEMON='1',
                      FASTRTPS_DEFAULT_PROFILES_FILE=str(release/'ros/install/share/rgbd_camera/fastdds_local_frames.xml'),
                      ROS_LOG_DIR=str(output/'ros-logs'))
    os.environ.pop('ROS_LOCALHOST_ONLY', None)
    state = private/'runtime'
    report = dict(domain=args.domain, modes=modes, state=str(state), runs=[])

    def command(*argv, check=True):
        process = subprocess.run([cli, 'runtime', *argv, '--json', '--site', str(site_path)],
                                 text=True, capture_output=True, timeout=40)
        with (output/'commands.log').open('a') as log:
            print(argv, process.returncode, process.stdout, process.stderr, file=log)
        if check:
            process.check_returncode()
        return process

    with (output/'manager.log').open('w') as log:
        manager = subprocess.Popen([str(release/'venv/bin/python'), '-m', 'robot_runtime.manager',
                                    '--profile', str(profile_path), '--state', str(state)], stdout=log, stderr=log)
        rclpy.init()
        try:
            deadline = time.monotonic() + 25
            while command('status', check=False).returncode:
                require(time.monotonic() < deadline and manager.poll() is None, 'private manager unavailable')
                time.sleep(.2)
            for _ in range(2):
                observer = ZedObserver('zed_off_verify', 'zed_usb_bench/camera', False, 5.0, images=True, backend='zed')
                observer.optical_frame = graph['robot_model']['mounts']['front_camera']['optical_frame']
                running = False
                try:
                    started = time.monotonic()
                    command('start', 'perception', '--mode', 'zed-camera')
                    running = True
                    deadline = started + 60
                    first_received = None
                    measuring = False
                    status_at_start = None
                    while time.monotonic() < deadline:
                        rclpy.spin_once(observer, timeout_sec=.2)
                        if observer.statuses:
                            s = observer.statuses[-1]
                            require(s.state != 'error', s.detail)
                        if observer.frames and first_received is None:
                            first_received = time.monotonic()
                        if first_received and not measuring and time.monotonic()-first_received >= 2 and observer.statuses:
                            # Initial discovery and the one-time full-frame depth sample can skip callbacks.
                            # Count delivered frames and status counter deltas over the settled window.
                            status_at_start = observer.statuses[-1]
                            observer.frames.clear()
                            observer.age_ms.clear()
                            observer.standard_counts = dict.fromkeys(observer.standard_counts, 0)
                            measuring = True
                            deadline = time.monotonic() + args.seconds
                    require(measuring, 'camera did not enter the measurement window')
                    require(len(observer.frames) >= 2 and all(observer.standard_counts.values()), 'missing camera output')
                    first, last = observer.frames[0], observer.frames[-1]
                    elapsed = (last['acquisition_ns'] - first['acquisition_ns']) / 1e9
                    s = observer.statuses[-1]
                    require(s.state == 'streaming' and not (s.stereo_enabled or s.imu_enabled or s.combined_imu_enabled),
                            'unexpected camera status')
                    require(elapsed >= args.seconds - 1 and observer.depth_sample['valid_fraction'] > 0,
                            'insufficient RGB-D coverage')
                    require(observer.count_publishers('/zed_usb_bench/odometry/estimate') == 0,
                            'odometry publisher in Off')
                    require('max_sdk_uvc_delta_ns=' in s.detail, 'expected the bench provider build')
                    report['runs'].append(dict(frames=len(observer.frames), seconds=elapsed,
                        hz=(len(observer.frames)-1)/elapsed, start_to_first_s=first_received-started,
                        generation=first['generation'], calibration_id=first['calibration_id'],
                        external_sequence_gaps=last['sequence']-first['sequence']+1-len(observer.frames),
                        standard=observer.standard_counts, depth=observer.depth_sample,
                        reader_age_p95_ms=percentile(observer.age_ms,.95), status=s.detail,
                        status_at_start=status_at_start.detail, status_interval_s=(s.observed_ns-status_at_start.observed_ns)/1e9,
                        provider_sequence_gaps=s.sequence_gaps-status_at_start.sequence_gaps,
                        clock_discontinuities=s.clock_discontinuities, rejected_pairs=s.rejected_pairs))
                    save(output/'results.json', report)
                finally:
                    observer.destroy_node()
                    if running:
                        command('stop', 'perception')
                        deadline = time.monotonic() + 35
                        while True:
                            snapshot = json.loads(command('status', '--fresh').stdout)
                            unit = next(u for u in snapshot['units'] if u['unit_id'] == 'perception')
                            if not unit['blocked']:
                                break
                            require(time.monotonic() < deadline, 'perception ownership did not clear')
                            time.sleep(.25)
            require(report['runs'][0]['generation'] != report['runs'][1]['generation'], 'generation repeated on restart')
        finally:
            rclpy.shutdown()
            manager.terminate()
            manager.wait(timeout=25)
    print(json.dumps(report))


if __name__ == '__main__':
    main()
