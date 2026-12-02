# ZED GEN_3 and cuVSLAM on the December motion and lens-cover recordings

On Jah, ZED SDK 5.6.0 GEN_3 flagged loss of visual support on **all 266 binocular-dark pairs** in both VO and VIO. Both modes regained visual support on frame 1,467, **267 ms after the first pair outside the darkness threshold**, and kept it through the end of the recording. The top-level SDK pose state stayed `OK` throughout. Any consumer that needs to know whether vision is contributing must read the detailed odometry and fusion states.

## Measured motion

Displacement is the body-left component between the stationary start and the hold at the measured 340 mm mark. Drift compares the 4–6 s and 35–37 s holds. The signed yaw is the turn relative to the far-mark hold. The turn was approximately 45° clockwise and the recording ended on the return slide. [Scoring windows](score.py)

| Estimator | Leftward travel | Error from 340 mm | Clockwise turn (signed yaw) | Stationary drift over 31 s |
| --- | ---: | ---: | ---: | ---: |
| GEN_3 VO | 330.56 mm | −9.44 mm | −45.40° | 0.39 mm / 0.038° |
| cuVSLAM VO | 330.28 mm | −9.72 mm | −45.51° | 3.50 mm / 0.308° |
| GEN_3 VIO | 332.60 mm | −7.40 mm | −45.37° | 0.18 mm / 0.034° |
| cuVSLAM VIO | 323.21 mm | −16.79 mm | −45.60° | 0.61 mm / 0.063° |

GEN_3 VO reported visual tracking and GEN_3 VIO reported visual-inertial tracking on all 2,250 motion pairs. The translation reference was on the hand-positioned housing and the pose origin was the left eye. The approximate turn provides no independent angular error measurement.

## Stationary binocular cover

Original stereo intensities defined the same 266 dark pairs used in the December cuVSLAM report, zero-based frames 1,193–1,458 inclusive. At frame 1,459 the right-eye mean rose above the 12/255 threshold while the left remained below it. Both views continued brightening. The last 12 poses form the late-clear median, relative to the 35–37 s clear reference.

| Estimator | What it reported on the 266 dark pairs | Peak apparent displacement while dark | Late-clear displacement |
| --- | --- | ---: | ---: |
| GEN_3 VO | Insufficient features, fusion unavailable, identical pose on every pair | 6.42 mm | 6.37 mm |
| cuVSLAM VO | Successful pose on every pair | 97.725 m | 106.326 m |
| GEN_3 VIO | Inertial-only fusion on every pair | 40.20 mm | 40.27 mm |
| cuVSLAM VIO | Successful pose on every pair | 180.65 mm | 213.89 mm |

GEN_3 VO lost visual support at frame 1,190, 100 ms before the dark interval. VIO switched to inertial-only at frame 1,189, 133 ms before it. VO held the same position and orientation throughout darkness. Its 6.42 mm peak is the distance of that held pose from the earlier reference. At frame 1,467, VO returned to `VISUAL` and VIO to `VISUAL INERTIAL`. Both then had visual support on all 33 remaining pairs. The SDK's top-level pose state was `OK` on all 1,500 pairs, including those without visual support. cuVSLAM also reported success on every pair and exposed no per-image visual-contribution state in these recordings.

![Displacement from the clear reference and the measured intervals of binocular darkness and GEN_3 vision loss](cover-comparison.png)

This recording shows GEN_3 detecting visual loss and resuming visual tracking. A positional offset remained after clearing, especially in VIO. A frozen pose during a stationary cover provides no accuracy evidence for movement under cover. These results support evaluating GEN_3 with its detailed states exposed to consumers. The existing physical exposure-midpoint requirement for production ZED odometry remains open.

## Reproducibility

The four new SDK runs used SVO input on Jah, GEN_3 with area memory, pose smoothing and floor/gravity origin alignment disabled, and IMU fusion enabled only in VIO. The previously completed December cuVSLAM runs were rescored. Their output matched the original numeric report exactly. Each mode produced 2,250 exact pose/status joins on the guided take and 1,500 on the cover take. For every matched SDK and cuVSLAM run, the decoded frame and IMU ledgers and the intrinsics and extrinsics files were byte-identical. The SVO SHA-256 matched each original capture audit, which checks both eyes and all recorded IMU samples. All time comparisons use recorded measurement time.

The November detailed-status executable was verified against the December stock replay source. Its only source changes open a diagnostic ledger, read the SDK status on each grab and close the ledger. The executable SHA-256 was `37ae6a83704d64c58c0a3c2da55bc6227ccfa172d2c27fdf802ffa4821b5e139` and the positional tracking model SHA-256 was `d005714face6bd6e49023216bd71418aa73ff8275874e2fe3a25d0244f3bbb21`. Full per-frame poses, status, fusion details, manifests and checksums remain under `sdk-gen3-replay/` in the December private Jah experiment. The workstation retains the original SVOs. [Bench commands](bench.md#gen_3-comparison-on-the-archived-december-takes) · [GEN_3 results](gen3-scored.json) · [cuVSLAM results](measurements.json)
