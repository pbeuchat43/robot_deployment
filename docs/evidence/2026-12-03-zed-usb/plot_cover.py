#!/usr/bin/env python3
"""Plot displacement and per-image vision loss during the December binocular cover."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
from itertools import groupby
from pathlib import Path
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from score import read


def plot(root, compare, destination):
    fig, (axis, events) = plt.subplots(2, 1, figsize=(8.2, 4.8), sharex=True,
                                     gridspec_kw={'height_ratios': [3, 1]}, layout='constrained')
    colors = {'zed': '#12634f', 'isaac': '#943c1b'}
    labels = {'zed': 'GEN_3', 'isaac': 'cuVSLAM'}
    clip = 'cover-light'
    live = read(root/clip/'captures.csv')
    masks = [('Both eyes dark', [max(float(r['left_mean']), float(r['right_mean'])) < 12 for r in live])]
    for estimator in ('zed', 'isaac'):
        for mode in ('vo', 'vio'):
            run = root/f'{clip}-{estimator}-{mode}'
            _, stamps, poses, _, _ = compare.load(run)
            times = [(s-stamps[0])/1e9 for s in stamps]
            origin = compare.centre([poses[s] for s,t in zip(stamps,times) if 35 <= t < 37 and s in poses])
            distances = [compare.relative(origin, poses[s])['displacement_mm'] if s in poses else float('nan')
                         for s in stamps]
            axis.plot(times, distances, '-' if mode == 'vo' else '--', color=colors[estimator],
                      linewidth=1.7, label=f'{labels[estimator]} {mode.upper()}')
            if estimator == 'zed':
                details = read(run/'tracking_details.csv')
                if [int(r['image_ns']) for r in details] != stamps:
                    raise ValueError('SDK detail stamp differs from recorded frame')
                masks.append((f'{labels[estimator]} {mode.upper()} vision lost',
                              [r['tracking_fusion_status'] not in ('VISUAL', 'VISUAL INERTIAL') for r in details]))
    for row, (label, mask) in enumerate(masks):
        for state, group in groupby(range(len(mask)), key=mask.__getitem__):
            if state:
                indices = list(group)
                end = min(indices[-1]+1, len(times)-1)
                events.broken_barh([(times[indices[0]], times[end]-times[indices[0]])], (row-.30,.60),
                                   facecolors='#48596b' if row == 0 else colors['zed'])
    axis.set_title('Stationary camera during binocular cover', loc='left', fontweight='bold')
    axis.set_yscale('symlog', linthresh=1)
    axis.set_ylim(0, 200000)
    axis.set_yticks([0, 1, 10, 100, 1000, 10000, 100000], ['0','1','10','100','1k','10k','100k'])
    axis.set_ylabel('Distance from clear reference (mm)')
    axis.grid(axis='y', alpha=.25)
    axis.legend(ncol=2, loc='lower right', frameon=False)
    events.set_yticks(range(len(masks)), [label for label,_ in masks])
    events.invert_yaxis()
    events.set_xlim(36, times[-1])
    events.set_xlabel('Seconds from first recorded pair')
    for ax in (axis, events):
        ax.spines[['top','right']].set_visible(False)
    fig.savefig(destination, dpi=160)
    plt.close(fig)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('experiment', type=Path)
    parser.add_argument('comparison_tools', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    sys.path.insert(0,str(args.comparison_tools.resolve()))
    import compare
    plot(args.experiment,compare,args.destination)
