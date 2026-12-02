#!/usr/bin/env python3
"""Record a short diagnostic live Isaac run using the November stereo overlay."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import time


def stop(child):
    if child is None or child.poll() is not None:
        return
    for sig, seconds in ((signal.SIGINT, 20), (signal.SIGTERM, 6), (signal.SIGKILL, 3)):
        os.killpg(child.pid, sig)
        try:
            child.wait(timeout=seconds)
            return
        except subprocess.TimeoutExpired:
            continue
    raise RuntimeError('Could not stop private child process')


def wait_for(path, children, seconds):
    deadline = time.monotonic() + seconds
    while not path.is_file():
        if time.monotonic() > deadline or any(p.poll() is not None for p in children):
            raise RuntimeError(f'No {path.name} from private graph; see run logs')
        time.sleep(.1)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('site', 'output', 'release', 'prior'):
        p.add_argument('--' + name, type=Path, required=True)
    p.add_argument('--mode', choices=('vo', 'vio'), required=True)
    args = p.parse_args()
    os.umask(0o077)
    out = args.output.resolve()
    out.mkdir(mode=0o700)
    if shutil.disk_usage(out).free < 2_000_000_000:
        raise RuntimeError('Need 2 GB free for the two short stereo streams')
    overlay = args.prior.resolve()/'input/overlay-remap'
    cli = args.prior.resolve()/'isaac/run.sh'
    sdk = args.release.resolve()/'build/zed-session'
    device = json.loads(args.site.read_text())['hardware']['front_camera']['device_ids']['zed_2i']
    (out/'stereo').mkdir()
    if not Path(os.environ['FASTRTPS_DEFAULT_PROFILES_FILE']).is_file():
        raise RuntimeError('Source the same-host DDS profile first')
    env = dict(os.environ, ROS_LOG_DIR=str(out/'ros-logs'), ZED_DIR=str(sdk), HOME=str(sdk),
               LUCID_EXPERIMENT_STEREO_OUTPUT=str(out/'stereo'), LUCID_EXPERIMENT_STEREO_MODE=args.mode,
               LD_LIBRARY_PATH=f"{overlay}:{sdk}/lib:{os.environ['LD_LIBRARY_PATH']}")
    options = ['--ros-args', '-r', '__node:=camera']
    for setting in ['backend:=zed', f"device_id:='{device}'", 'width:=1280', 'height:=720', 'fps:=30.0',
                    f'zed_settings_path:={sdk}/settings']:
        options += ['-p', setting]
    namespace = '/zed_svo_experiment/visual_slam/'
    topics = [namespace + s for s in ('image_0','image_1','camera_info_0','camera_info_1','tracking/odometry','status')]
    if args.mode == 'vio':
        topics.append(namespace + 'imu')
    topics += ['/camera/status','/tf_static']
    isaac = camera = bag = None
    with (out/'isaac.log').open('w') as a, (out/'camera.log').open('w') as c, (out/'bag.log').open('w') as b:
        try:
            isaac = subprocess.Popen([cli, args.mode, os.environ['ROS_DOMAIN_ID'], out],
                start_new_session=True, stdout=a, stderr=a)
            wait_for(out/'isaac/ready', [isaac], 35)
            camera = subprocess.Popen([args.release/'ros/install/lib/rgbd_camera/camera_node', *options],
                env=env, start_new_session=True, stdout=c, stderr=c)
            wait_for(out/'isaac/tracking', [isaac,camera], 50)
            bag = subprocess.Popen(['ros2','bag','record','-o',str(out/'bag'),'-s','mcap','--topics',*topics],
                stdin=subprocess.DEVNULL, start_new_session=True, stdout=b, stderr=b)
            start = time.monotonic_ns()
            for _ in range(20):
                time.sleep(.5)
                if any(process.poll() is not None for process in (bag,camera,isaac)):
                    raise RuntimeError('Diagnostic child exited during recording')
            (out/'record-window.json').write_text(json.dumps([start,time.monotonic_ns()]))
        finally:
            try:
                stop(bag)
            finally:
                try:
                    stop(camera)
                finally:
                    stop(isaac)
    subprocess.run(['ros2','bag','info',str(out/'bag')], check=True)


if __name__ == '__main__':
    main()
