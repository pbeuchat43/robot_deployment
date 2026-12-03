#!/usr/bin/env python3
"""Read a private normal-launcher MCAP and verify GEN_3 capture joins and continuity."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
from collections import Counter
import json
from pathlib import Path

import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


def require(condition, message):
    if not condition:
        raise ValueError(message)


def capture_key(c):
    return c.source_id, c.generation, c.stream_id, c.sequence


def evidence(message):
    c = message.capture
    return (message.calibration_id, c.acquisition_ns, c.received_ns, c.clock_domain, c.unix_offset_ns,
            c.exposure_midpoint_ns, c.exposure_duration_ns)


def audit(path, namespace, mode, cover, stale, camera_generation=None):
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(path), storage_id='mcap'), rosbag2_py.ConverterOptions('', ''))
    ns = '/' + namespace.strip('/')
    frames, samples, outcomes = {}, {}, {}
    statuses, qualities = Counter(), Counter()
    excluded = Counter()
    timeout_keys = set()
    previous = None
    expired = False
    estimator_generations = set()
    recovery = resumed = False
    ages = []
    types = {t.name: get_message(t.type) for t in reader.get_all_topics_and_types() if t.name.startswith(ns + '/')}
    while reader.has_next():
        topic, data, _ = reader.read_next()
        name = topic.removeprefix(ns + '/')
        if name not in ('camera/frames', 'camera/zed_tracking_sample', 'odometry/outcome', 'odometry/status'):
            continue
        msg = deserialize_message(data, types[topic])
        if camera_generation:
            generation = msg.camera_generation if name == 'odometry/status' else msg.capture.generation
            if generation != camera_generation:
                excluded[name] += 1
                continue
        if name == 'odometry/status':
            statuses[msg.state, msg.reason] += 1
            continue
        key, identity = capture_key(msg.capture), evidence(msg)
        require(key[2] == 'rgbd' and identity[-2:] == (0, 0), 'unexpected exposure convention')
        if name == 'camera/frames':
            require(key not in frames and len(msg.rgb.data) == msg.rgb.step * msg.rgb.height and
                    len(msg.depth.data) == msg.depth.step * msg.depth.height, 'duplicate/incomplete RGB-D frame')
            frames[key] = identity
            continue
        detail = (msg.sdk_image_ns, msg.sdk_pose_ns, msg.pose_state, msg.odometry_state, msg.fusion_state)
        require(msg.mode == mode and abs(msg.capture.acquisition_ns - msg.sdk_image_ns) <= 1000, 'wrong mode or SDK/UVC join')
        require(msg.header.stamp.sec * 10**9 + msg.header.stamp.nanosec == msg.sdk_image_ns + msg.capture.unix_offset_ns,
                'wrong ROS stamp')
        if name == 'camera/zed_tracking_sample':
            require(key not in samples, 'duplicate owner sample')
            samples[key] = identity, detail, msg.pose_valid
            continue
        require(msg.timing_reference == 'zed_sdk_image', 'wrong public timing reference')
        if msg.event == 'input_timeout':
            require(key not in timeout_keys and msg.quality == 'stale' and not msg.pose_available and
                    msg.published_ns > msg.valid_until_ns, 'invalid or repeated timeout')
            timeout_keys.add(key)
            expired = True
            previous = None
            continue
        require(msg.event == 'capture' and key not in outcomes, 'duplicate or unknown capture outcome')
        require(msg.capture.received_ns <= msg.published_ns <= msg.valid_until_ns, 'expired public capture')
        require(msg.quality in ('visual', 'visual_inertial', 'inertial_only', 'lost'), 'unknown public quality')
        visual = msg.quality in ('visual', 'visual_inertial')
        require(msg.pose_available == (visual or msg.quality == 'inertial_only'), 'incorrect pose availability')
        if msg.pose_available:
            require(msg.sdk_image_ns == msg.sdk_pose_ns and msg.pose_state == 'OK' and msg.odometry_state == 'OK',
                    'unmatched/invalid SDK pose')
            expected = {'visual': 'VISUAL', 'visual_inertial': 'VISUAL_INERTIAL', 'inertial_only': 'INERTIAL'}
            require(msg.fusion_state.replace(' ', '_') == expected[msg.quality] and
                    (mode == 'vio' or msg.quality == 'visual'), 'fusion/quality mismatch')
        generation = (key[:2], msg.calibration_id, msg.configuration_id, msg.estimator_generation)
        estimator_generations.add(msg.estimator_generation)
        if expired and visual:
            require(msg.anchor, 'first visual pose after expiry did not anchor')
            expired = False
        if previous and visual:
            seq, old_generation, epoch, old_visual, old_quality, old_anchor = previous
            continuous = generation == old_generation and key[-1] == seq + 1
            if continuous and not old_visual:
                require(msg.anchor and msg.association_epoch > epoch, 'bridged visual loss')
                recovery |= old_quality == ('inertial_only' if mode == 'vio' else 'lost')
            if not msg.anchor:
                require(continuous and old_visual and msg.association_epoch == epoch, 'missing anchor or missing recorded outcome')
                resumed |= recovery and old_anchor
        previous = key[-1], generation, msg.association_epoch, visual, msg.quality, msg.anchor
        ages.append((msg.published_ns - msg.capture.acquisition_ns) / 1e6)
        qualities[msg.quality] += 1
        outcomes[key] = identity, detail, msg.pose_available
    missing_frames = outcomes.keys() - frames.keys()
    missing_samples = outcomes.keys() - samples.keys()
    for key in outcomes.keys() & frames.keys() & samples.keys():
        identity, detail, pose = outcomes[key]
        require(identity == frames[key] == samples[key][0] and detail == samples[key][1] and
                (not pose or samples[key][2]), 'mismatched original frame or owner sample')
    require(outcomes and any(q in qualities for q in ('visual', 'visual_inertial')), 'missing supported tracking')
    require(any(key[0] == 'tracking' for key in statuses), 'no tracking heartbeat')
    ages.sort()
    print(json.dumps(dict(frames=len(frames), samples=len(samples), outcomes=len(outcomes),
        excluded_other_generation=excluded, outcomes_without_frame=len(missing_frames), outcomes_without_sample=len(missing_samples),
        frames_without_outcome=len(frames.keys()-outcomes.keys()), quality=qualities,
        status={'/'.join(k): v for k, v in statuses.items()}, timeout_events=len(timeout_keys),
        recovery_anchor=recovery, resumed_increment=resumed, publish_age_p95_ms=ages[int(.95*(len(ages)-1))],
        estimator_generations=sorted(estimator_generations),
        camera_generations=sorted({k[1] for k in outcomes})), indent=2))
    require(not missing_frames and not missing_samples, 'recording cannot verify every original capture join')
    if cover:
        require(recovery and resumed and any(k[0] == 'lost' for k in statuses), 'cover/loss/recovery evidence incomplete')
    if stale:
        require(timeout_keys and any(k[0] == 'stale' for k in statuses), 'missing stale expiry evidence')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('bag', type=Path)
    p.add_argument('--namespace', default='zed_usb_bench')
    p.add_argument('--mode', choices=('vo', 'vio'), required=True)
    p.add_argument('--camera-generation', help='Audit one camera session in a recording spanning a restart')
    p.add_argument('--require-cover', action='store_true')
    p.add_argument('--require-stale', action='store_true')
    args = p.parse_args()
    audit(args.bag, args.namespace, args.mode, args.require_cover, args.require_stale, args.camera_generation)
