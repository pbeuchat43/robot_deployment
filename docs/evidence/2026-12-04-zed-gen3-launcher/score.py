#!/usr/bin/env python3
"""Score held poses and left-image darkness in one private normal-launcher MCAP."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np
import rosbag2_py
from rclpy.serialization import deserialize_message
from rgbd_camera_interfaces.msg import Frame
from visual_odometry_interfaces.msg import TrackingOutcome


def score(args):
    sys.path.insert(0, str(args.odometry / 'tools/zed_svo_compare'))
    from compare import centre, relative
    windows = json.loads(args.windows.read_text())[args.mode]
    ns = '/' + args.namespace.strip('/')
    frame_topic, pose_topic = ns + '/camera/frames', ns + '/odometry/outcome'
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(args.bag), storage_id='mcap'), rosbag2_py.ConverterOptions('', ''))
    reader.set_filter(rosbag2_py.StorageFilter(topics=[frame_topic, pose_topic]))
    images, poses = {}, {}
    for_frame = None
    while reader.has_next():
        topic, data, _ = reader.read_next()
        if topic == frame_topic:
            m = deserialize_message(data, Frame)
            c = m.capture
            if args.generation and c.generation != args.generation:
                continue
            pixels = np.frombuffer(m.rgb.data, dtype=np.uint8).reshape(m.rgb.height, m.rgb.step)
            bgr = pixels[:, :3*m.rgb.width].reshape(m.rgb.height, m.rgb.width, 3)
            images[c.generation, c.sequence] = c.acquisition_ns, float(bgr[::16, ::16].mean())
        else:
            m = deserialize_message(data, TrackingOutcome)
            if m.mode != args.mode or m.event != 'capture' or (args.generation and m.capture.generation != args.generation):
                continue
            if for_frame is not None and for_frame != m.capture.generation:
                raise ValueError('select one motion run with --generation')
            for_frame = m.capture.generation
            t, q = m.pose.position, m.pose.orientation
            poses[m.capture.sequence] = (m.capture.acquisition_ns, m.quality, m.anchor,
                ((t.x, t.y, t.z), (q.x, q.y, q.z, q.w)) if m.pose_available else None)
    frames = {seq: row for (gen, seq), row in images.items() if gen == for_frame}
    if not frames or not poses:
        raise ValueError('missing camera frames or tracking outcomes')
    start = min(t for t, _ in frames.values())
    picks = {}
    for name, (lo, hi) in windows.items():
        selected = [pose for seq, (stamp, quality, _, pose) in poses.items() if seq in frames and
                    quality in ('visual', 'visual_inertial') and lo <= (stamp-start)/1e9 < hi]
        if len(selected) < 5:
            raise ValueError('insufficient visually supported poses in ' + name)
        picks[name] = centre(selected)
    result = dict(translation=relative(picks['origin'], picks['far']), turn=relative(picks['far'], picks['turned']),
                  returned=relative(picks['origin'], picks['returned']), stationary=relative(picks['stationary'], picks['origin']),
                  cover_residual=relative(picks['before_cover'], picks['after_cover']))
    dark = sorted(seq for seq, (_, brightness) in frames.items() if brightness < 12)
    clear = next(seq for seq in sorted(frames) if seq > dark[-1])
    lost_quality = 'inertial_only' if args.mode == 'vio' else 'lost'
    in_dark = Counter(poses[s][1] if s in poses else 'outcome_missing' for s in dark)
    # Follow the loss interval containing the middle dark pair backwards to its start.
    seqs = sorted(poses)
    mid = next(i for i, s in enumerate(seqs) if s >= dark[len(dark)//2])
    if poses[seqs[mid]][1] != lost_quality:
        raise ValueError('middle of cover did not have expected loss state')
    while mid and poses[seqs[mid-1]][1] == lost_quality:
        mid -= 1
    loss = seqs[mid]
    recovery = next(s for s in seqs if s >= clear and poses[s][1] in ('visual', 'visual_inertial'))
    result.update(dark_counts=dict(in_dark), dark_seconds=(frames[clear][0]-frames[dark[0]][0])/1e9,
                  loss_relative_to_dark_ms=(poses[loss][0]-frames[dark[0]][0])/1e6,
                  recovery_relative_to_clear_ms=(poses[recovery][0]-frames[clear][0])/1e6,
                  recovery_anchor=poses[recovery][2], raw_camera_frames=len(frames),
                  raw_camera_span_s=(max(t for t, _ in frames.values())-start)/1e9,
                  frame_sequence_holes=max(frames)-min(frames)+1-len(frames))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('bag', type=Path)
    p.add_argument('--namespace', default='zed_usb_bench')
    p.add_argument('--generation')
    p.add_argument('--odometry', type=Path, required=True)
    p.add_argument('--windows', type=Path, required=True)
    p.add_argument('--mode', choices=['vo', 'vio'], required=True)
    print(json.dumps(score(p.parse_args()), indent=2))
