"""Installed estimator recipes and finite camera/model/odometry combinations."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import json
from pathlib import Path
import subprocess

from .configuration import camera_families, camera_outputs, require, file_digest


def model_names(selection):
    if selection == "camera":
        return []
    return ["cones", "coco"] if selection == "both" else [selection]


def needs_isaac(graph):
    settings = graph['site']['visual_odometry']
    if not settings['enabled']:
        return False
    return not settings.get('zed_gen3_bench') or any(family != 'zed' for family in camera_families(graph))


def modes(graph):
    enabled = graph['site']['visual_odometry']['enabled']
    front_camera = graph['site']['hardware']['front_camera']
    zed_presets = front_camera.get('zed_detection_presets', False)
    result = {}
    for camera in camera_families(graph):
        outputs, events = camera_outputs(graph["cameras"], graph["site"]["camera_profiles"][camera])
        models = ("camera", "cones", "coco", "both") if "aligned_depth" in outputs else ("camera",)
        odometry = ["off"]
        if enabled and {"raw_stereo", "rectified_stereo"} & outputs and "stereo_exposure_midpoint" in events:
            odometry.append("vo")
            if "combined_imu" in outputs and "imu_acquisition" in events:
                odometry.append("vio")
        if camera == "zed" and enabled and graph["site"]["visual_odometry"].get("zed_gen3_bench"):
            odometry = ["off", "vo", "vio"]
        for model in models:
            for mode in odometry:
                suffix = "" if mode == "off" else "-" + mode
                result[f"{camera}-{model}{suffix}"] = (camera, model, mode, "off")
            if camera == "zed" and zed_presets and model != "camera":
                result[f"zed-{model}-lucid-tracking"] = (camera, model, "off", "lucid_tracking")
                if model in front_camera["zed_onnx_models"]:
                    result[f"zed-{model}-onnx"] = (camera, model, "off", "zed_onnx")
    return result


def artifact(graph, release, *, check_available=False):
    path = Path(release) / 'visual-odometry/manifest.json'
    require(path.is_file() and path.stat().st_size < 4 * 1024 * 1024, 'Install the selected odometry backend before rendering or preparing VO/VIO')
    value = json.loads(path.read_text())
    require(value.get('schema_version') == 1 and value.get('backend') == graph['site']['visual_odometry']['backend'], 'Installed odometry backend differs from selected site')
    require(value['source_id'] == graph['sources']['components']['visual_odometry']['commit'] and
            value['camera_source_id'] == graph['sources']['components']['rgbd_camera']['commit'], 'Odometry image/prefix and host interface source revisions differ')
    require(file_digest(path.parent / 'estimator.yaml') == value['preset_sha256'], 'Estimator preset identity changed')
    if check_available:
        if value['backend'] == 'docker':
            try:
                found = subprocess.check_output(['/usr/bin/docker', '--host', 'unix:///var/run/docker.sock', 'image', 'inspect',
                                                 '--format', '{{.Id}}', value['image']], text=True, timeout=2).strip()
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError('Installed odometry image or Docker daemon is unavailable') from exc
            require(found == value['image'], 'Installed odometry image is unavailable')
        else:
            from .platform import package_version
            require(all(package_version(name) == version for name, version in value['host_packages'].items()),
                    'Native estimator host dependencies changed; prepare a new release')
            require((path.parent / 'run.sh').is_file() and (path.parent / 'install/setup.bash').is_file(), 'Native estimator prefix is unavailable')
    return value, file_digest(path)


def configure(graph, release, camera, profile, mode, mount, *, check_available):
    require(camera['fps'] == 30., 'Stereo odometry requires the admitted 30 Hz camera profile')
    if camera['backend'] == 'zed':
        require(graph['site']['visual_odometry'].get('zed_gen3_bench') and
                graph['site']['camera_profiles']['zed'] == 'zed-720p30-neural-gpu' and
                (camera['width'], camera['height'], camera['zed_capture_fps'], camera['zed_depth_mode'],
                 camera['zed_depth_device']) == (1280, 720, 30, 'NEURAL', 'GPU'), 'Unsupported GEN_3 bench profile')
        camera['zed_odometry_mode'] = mode
        namespace = '/' + graph['site']['ros']['namespace']
        components = graph['sources']['components']
        config = dict(schema_version=1, estimator='zed_gen3', mode=mode, timing_reference='zed_sdk_image',
                      namespace=namespace, camera_node=namespace + '/camera', source_id='zed:' + camera['device_id'],
                      frames=dict(body=mount['child_frame'], optical=mount['optical_frame'], odom='odom'),
                      optical_rotation_rpy_rad=mount['optical_rotation_rpy_rad'],
                      max_age_ns=round(camera['max_frame_age_ms'] * 1e6),
                      sdk_version=graph['sources']['dependencies']['zed']['version'],
                      camera_revision=components['rgbd_camera']['commit'],
                      adapter_revision=components['visual_odometry']['commit'])
        runner = Path(release) / 'ros/install/lib/zed_odometry_adapter/zed_odometry_adapter'
        if check_available:
            require(runner.is_file(), 'Install the GEN_3 host adapter before starting the bench profile')
        return dict(backend='zed_sdk', argv=[str(runner)], config=config, startup_timeout_seconds=90.)
    camera.update(publish_stereo=True, enable_imu=mode == 'vio', combine_imu=mode == 'vio')
    if camera['backend'] == 'oak':
        camera.update(imu_rate_hz=200 if mode == 'vio' else 0, mono_exposure_us=20000, mono_iso=800)
    else:
        require(camera['backend'] == 'realsense', 'No installed odometry recipe for this camera backend')
        camera['depth_width'], camera['depth_height'] = profile.get('stereo_native_depth', (640, 480))
    camera.update(left_frame=camera['backend'] + '_left_optical_frame',
                  right_frame=camera['backend'] + '_right_optical_frame',
                  imu_frame='oak_imu_native_frame' if camera['backend'] == 'oak' else 'realsense_imu_frame')
    value, manifest_sha = artifact(graph, release, check_available=check_available)
    namespace = '/' + graph['site']['ros']['namespace']
    config = dict(schema_version=1, mode=mode, camera_backend=camera['backend'], namespace=namespace,
                  camera_node=namespace + '/camera', executor='single' if camera['backend'] == 'realsense' else 'multi',
                  frames=dict(body=mount['child_frame'], odom='odom', left=camera['left_frame'], right=camera['right_frame'], imu=camera['imu_frame']),
                  preset_sha256=value['preset_sha256'], backend_identity=value['image'] if value['backend'] == 'docker' else 'sha256:' + manifest_sha)
    return dict(backend=value['backend'], manifest_sha256=manifest_sha, argv=value['argv'], config=config,
                startup_timeout_seconds=90.)


def docker_recipe(graph, release, environment):
    value, _ = artifact(graph, release)
    return dict(image=value['image'], argv=value['argv'], gpu=True, prepared_input='odometry',
                environment={**{key: environment[key] for key in ('ROS_DOMAIN_ID', 'ROS_AUTOMATIC_DISCOVERY_RANGE', 'RMW_IMPLEMENTATION')},
                             'FASTRTPS_DEFAULT_PROFILES_FILE': '/run/robot/fastdds.xml', 'ROS_LOG_DIR': '/tmp/ros-log', 'HOME': '/tmp'},
                mounts=[dict(source=str(Path(release) / 'ros/install/share/rgbd_camera/fastdds_local_frames.xml'), target='/run/robot/fastdds.xml')])
