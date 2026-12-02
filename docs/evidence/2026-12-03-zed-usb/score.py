#!/usr/bin/env python3
"""Score the operator's takes using windows selected from the original pixels and gyro."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
from collections import Counter
import csv
from itertools import groupby
import json
from pathlib import Path
import sys


def read(path):
    with path.open() as stream:
        return list(csv.DictReader(stream))


def vision_states(details):
    return dict(Counter(f"{row['odometry_status']} / {row['tracking_fusion_status']}" for row in details))


def cover_support(details, stamps, dark_first, clear_first):
    visual = [row['tracking_fusion_status'] in ('VISUAL', 'VISUAL INERTIAL') for row in details]
    losses = []
    for supported, frames in groupby(range(len(visual)), key=visual.__getitem__):
        if not supported:
            indices = list(frames)
            losses.append([indices[0], indices[-1]])
    first = next((i for i in range(clear_first, len(visual)) if visual[i]), None)
    last_loss = max((i for i in range(clear_first, len(visual)) if not visual[i]), default=clear_first-1)
    sustained = last_loss+1 if last_loss+1 < len(visual) else None
    return dict(states_while_dark=vision_states(details[dark_first:clear_first]),
                dark_frames_with_visual_support=sum(visual[dark_first:clear_first]),
                loss_intervals_inclusive=losses, clear_tail_frames=len(visual)-clear_first,
                clear_tail_visual_frames=sum(visual[clear_first:]),
                first_visual_frame_after_clear=first, sustained_visual_frame_after_clear=sustained,
                first_visual_delay_s=(stamps[first]-stamps[clear_first])/1e9 if first is not None else None)


def score(root, clip, mode, compare, estimator='isaac'):
    live = read(root/clip/'captures.csv')
    data = root/f'{clip}-{estimator}-{mode}'
    identity, stamps, poses, summary, _ = compare.load(data)
    if (summary['estimator'], summary['mode']) != (estimator, mode):
        raise ValueError('Replay manifest does not match the requested estimator and mode')
    audit = json.loads((root/f'audit-{clip}.json').read_text())
    if (len(stamps) != len(live) or identity[0] != audit['file_sha256']['stereo.svo2']
            or not audit['pixel_round_trip_pass'] or not audit['imu_round_trip_pass']):
        raise ValueError('Replay does not match the audited stereo and IMU recording')
    ids = {}
    for stamp, frame in zip(stamps, live, strict=True):
        # SVO stores IMAGE at microsecond precision. Verify the direction of truncation.
        if stamp != int(frame['image_ns'])//1000*1000 or not frame['uvc_sequence']:
            raise ValueError('SVO timestamp has no exact original capture mapping')
        ids[stamp] = int(frame['uvc_sequence'])
    if len(set(ids.values())) != len(stamps):
        raise ValueError('Capture IDs are not unique within the session')
    t0 = stamps[0]
    def window(lo, hi):
        group = [poses[s] for s in stamps if lo <= (s-t0)/1e9 < hi and s in poses]
        if not group:
            return None
        return compare.centre(group)
    def relative(a,b):
        return compare.relative(a,b) if a and b else None
    out = dict(summary, exact_software_capture_joins=len(set(poses) & ids.keys()))
    if estimator == 'zed':
        reference, *_ = compare.load(root/f'{clip}-isaac-{mode}')
        if identity != reference:
            raise ValueError('GEN_3 and Isaac recording, SDK, calibration or frame/IMU ledger differs')
        details = read(data/'tracking_details.csv')
        if [int(row['image_ns']) for row in details] != stamps:
            raise ValueError('Missing, repeated or out-of-order SDK tracking detail')
        out['sdk_detailed_states'] = vision_states(details)
    if clip == 'guided-34cm':
        origin = window(4,6)
        held = window(52,54)
        turn = window(60,62)
        out['stationary_4_to_36_s'] = relative(origin,window(35,37))
        out['outward'] = relative(origin,held)
        if out['outward']:
            out['leftward_error_mm'] = out['outward']['translation_xyz_mm'][1] - 340.
        out['turn_from_far_mark'] = relative(held,turn)
        out['after_reverse_turn'] = relative(held,window(67,69))
    else:
        clear = window(35,37)
        dark = [i for i,f in enumerate(live) if float(f['left_mean'])<12 and float(f['right_mean'])<12]
        if not dark or dark[-1]-dark[0]+1 != len(dark):
            raise ValueError('Expected one contiguous binocular dark interval')
        exit_index = dark[-1]+1
        if estimator == 'zed':
            out['sdk_visual_support'] = cover_support(details, stamps, dark[0], exit_index)
        covered = [poses[stamps[i]] for i in dark if stamps[i] in poses]
        recovered = next((s for s in stamps[exit_index:] if s in poses), None)
        out.update(dark_frames=len(dark), dark_first_frame=dark[0], clear_first_frame=exit_index,
                   dark_success=len(covered), peak_dark_displacement_mm=max(
                       (compare.relative(clear,p)['displacement_mm'] for p in covered), default=None),
                   first_success_after_clear_s=(recovered-stamps[exit_index])/1e9 if recovered else None,
                   late_clear_residual=relative(clear,compare.centre([poses[s] for s in stamps[-12:] if s in poses]))
                       if any(s in poses for s in stamps[-12:]) else None)
    return out


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('experiment', type=Path)
    p.add_argument('comparison_tools', type=Path)
    p.add_argument('--estimator', choices=('isaac','zed'), default='isaac')
    args = p.parse_args()
    sys.path.insert(0,str(args.comparison_tools.resolve()))
    import compare
    print(json.dumps({clip:{mode:score(args.experiment,clip,mode,compare,args.estimator) for mode in ('vo','vio')}
                      for clip in ('guided-34cm','cover-light')},indent=2))
