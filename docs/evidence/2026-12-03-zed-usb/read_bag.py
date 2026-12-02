#!/usr/bin/env python3
"""Read every stored message and join the recorded private ROS inputs and outputs."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path

import rosbag2_py
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def audit(run):
    rows = read(run/'stereo/stereo.csv')
    frames = {int(f['sdk_image_ns']):f for f in rows}
    source = {(f['generation'],f['sequence']) for f in frames.values()}
    if len(frames) != len(rows) or len(source) != len(rows):
        raise ValueError('Repeated SDK event or original capture identity')
    sent = {s for s,f in frames.items() if int(f['stereo_submit_ns']) > 0}
    poses = {int(p['sdk_image_ns']) for p in read(run/'isaac/poses.csv') if int(p['valid'])}
    ok = {int(s['sdk_image_ns']) for s in read(run/'isaac/statuses.csv') if int(s['state']) == 1}
    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=str(run/'bag'), storage_id='mcap'), rosbag2_py.ConverterOptions('',''))
    types = {t.name:get_message(t.type) for t in reader.get_all_topics_and_types()}
    counts, stamps = Counter(), defaultdict(set)
    while reader.has_next():
        topic,data,_ = reader.read_next()
        msg = deserialize_message(data,types[topic])
        name = topic.rsplit('/',1)[1]
        counts[topic] += 1
        if topic.startswith('/zed_svo_experiment/'):
            stamp = msg.header.stamp.sec*10**9 + msg.header.stamp.nanosec
            if name.startswith('image_') and ((msg.width,msg.height,msg.encoding) != (1280,720,'mono8')
                                              or len(msg.data) != msg.step*msg.height):
                raise ValueError('Incomplete recorded eye')
            if name != 'status' or msg.vo_state == 1:
                stamps[name].add(stamp)
    joined = set.intersection(*(stamps[k] for k in ('image_0','image_1','camera_info_0','camera_info_1','odometry','status')))
    qualified = sent & poses & ok
    if not joined or not joined <= qualified:
        raise ValueError('Stored full stereo/pose/status join failed')
    first,last = min(qualified),max(qualified)
    return dict(captures=len(frames),submitted=len(sent),pose_status_capture_matches=len(qualified),
                submitted_without_success=len(sent-qualified),observed_hz=(len(qualified)-1)*1e9/(last-first),
                capture_span_s=(last-first)/1e9,source_sequence_gaps=(
                    int(frames[last]['sequence'])-int(frames[first]['sequence'])+1-len(qualified)),
                max_sdk_uvc_ns=max(abs(s-int(f['acquisition_ns'])) for s,f in frames.items()),
                bag_complete_joins=len(joined),bag_counts=counts,recorded_imu_distinct=len(stamps['imu']),
                stereo_counters=read(run/'stereo/stereo_summary.csv')[0])


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('run', type=Path)
    print(json.dumps(audit(p.parse_args().run),indent=2))
