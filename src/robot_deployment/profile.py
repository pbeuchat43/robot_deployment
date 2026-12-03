#!/usr/bin/env python3
"""Render the selected composition through the independently owned runtime schema."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import json
from pathlib import Path

from .configuration import CAMERA_LABELS, CAMERA_SDK, VARIANTS, camera_families, load, structure_identity
from .odometry import docker_recipe, model_names, modes as admitted_modes


def build_profile(graph, site_path, release, output):
    """Derive all artifact paths from one release; never probe devices or use IPC."""
    release, output = Path(release).resolve(), Path(output).resolve()
    source = graph["site"]
    families = camera_families(graph)
    sdk_names = [name for family, name in CAMERA_SDK.items() if family in families]
    data = Path(source["storage"]["data_root"])
    site = dict(robot_id=source["robot_id"], runtime_namespace=source["runtime_namespace"],
        workdir=str(data / "work"), native_prefix=str(release / "av-native"),
        ros_namespace=source["ros"]["namespace"], ros_domain_id=source["ros"]["domain_id"],
        ros_setup=str(release / "ros/install/setup.bash"), runtime_python=str(release / "venv/bin/python"),
        state=str(data / "runtime"), media_host=source["network"]["media_address"],
        media_udp_port=source["network"]["media_udp_port"],
        sdk_library_paths=[str(release / "sdk" / name / "lib") for name in sdk_names])
    work = Path(site["workdir"])
    native = Path(site["native_prefix"])
    wrapper = str(graph["root"] / "tools/with_ros.sh")
    namespace = "/" + site["ros_namespace"].strip("/")
    environment = dict(PATH="/usr/bin:/bin", RGBD_SETUP=site["ros_setup"],
        ROS_DOMAIN_ID=str(site["ros_domain_id"]), ROS_AUTOMATIC_DISCOVERY_RANGE="LOCALHOST",
        RMW_IMPLEMENTATION="rmw_fastrtps_cpp", ROS_LOG_DIR=str(work / "ros-log"),
        FASTRTPS_DEFAULT_PROFILES_FILE=str(release / "ros/install/share/rgbd_camera/fastdds_local_frames.xml"),
        LD_LIBRARY_PATH=":".join(site.get("sdk_library_paths", [])))
    if "zed" in families:
        from .zed import session_prefix
        environment["ZED_DIR"] = str(session_prefix(release))
    perception_environment = dict(environment)
    if "zed" in families:
        # Runtime clears inherited variables. SDK 5.6.0 needs a HOME during
        # live initialization even with explicit settings and resource paths.
        perception_environment["HOME"] = environment["ZED_DIR"]
    admitted = admitted_modes(graph)
    has_odometry = any(odometry != "off" for _, _, odometry, _ in admitted.values())
    has_zed_presets = any(detection != "off" for _, _, _, detection in admitted.values())
    model_labels = {"camera": "Camera only", "cones": "Cones", "coco": "COCO 80", "both": "Cones + COCO 80"}
    preset_labels = {"off": "Lucid detection", "lucid_tracking": "Lucid + ZED tracking (experimental)",
                     "zed_onnx": "ZED ONNX + tracking (experimental)"}
    modes = []
    for identity, (camera, model, odometry, detection) in admitted.items():
        camera_profile = source["camera_profiles"][camera]
        label = CAMERA_LABELS[camera]
        model_label = model_labels[model]
        selections = dict(camera=camera, model=model)
        if has_odometry:
            selections["odometry"] = odometry
        if has_zed_presets:
            selections["detection"] = detection
        detail = camera_profile if detection == "off" else preset_labels[detection]
        entry = dict(id=identity, label=f"{label} / {model_label} / {detail}" + (" / " + odometry.upper() if odometry != "off" else ""),
                     selections=selections, argv=["/bin/bash", wrapper, site["runtime_python"], "-m", "robot_deployment.launch"])
        if camera != "zed" and odometry != "off" and source["visual_odometry"]["backend"] == "docker":
            entry["docker"] = docker_recipe(graph, release, environment)
        modes.append(entry)
    default_camera = VARIANTS[source["hardware"]["front_camera"]["variant"]]
    default_mode = default_camera + ("-both" if default_camera + "-both" in admitted else "-camera")
    selected = next(mode for mode in modes if mode["id"] == default_mode)
    perception = dict(id="perception", label="RGB-D perception", argv=selected["argv"],
        launch_modes=modes, default_launch_mode=default_mode,
        launch_selections=[dict(id="camera", label="Camera", choices=[
            dict(id=camera, label=CAMERA_LABELS[camera]) for camera in families]),
            dict(id="model", label="Models", choices=[
                dict(id=model, label=label) for model, label in model_labels.items()
                if any(mode["selections"]["model"] == model for mode in modes)])],
        working_directory=str(work), environment=perception_environment, stop=dict(signal="SIGINT", timeout_seconds=20), public_logs=True,
        preparation=dict(argv=[site["runtime_python"], "-m", "robot_deployment.preparation",
            "--site", str(Path(site_path).resolve()), "--definitions", str(graph["root"]),
            "--release", str(release), "--expected-structure", structure_identity(graph)], timeout_seconds=5))
    video_environment = dict(environment, GST_PLUGIN_PATH=str(native / "gstreamer"),
        GST_REGISTRY=str(work / "gst-registry.bin"), ROBOT_AV_GI_OVERRIDES=str(native / "gi"), PYTHONPATH=str(native / "python"))
    video = dict(id="video", label="Perception video", argv=["/bin/bash", wrapper, site["runtime_python"],
        "-m", "robot_runtime.av.worker", "--profile", str(output), "--state", site["state"], "--capability", "video"],
        working_directory=str(work), environment=video_environment,
        stop=dict(signal="SIGINT", timeout_seconds=15), public_logs=True)
    topics = []
    if has_odometry:
        perception["launch_selections"].append(dict(id="odometry", label="Odometry", choices=[
            dict(id=mode, label=label) for mode, label in (("off", "Off"), ("vo", "VO"), ("vio", "VIO"))
            if any(value["selections"]["odometry"] == mode for value in modes)]))
    if has_zed_presets:
        perception["launch_selections"].append(dict(id="detection", label="Detection preset", choices=[
            dict(id=mode, label=label) for mode, label in preset_labels.items()
            if any(value["selections"]["detection"] == mode for value in modes)]))
    def status(identity, label, node, interface, fields, active_modes=None):
        topics.append(dict(id=identity, label=label, unit_id="perception", node=namespace + "/" + node,
            name=namespace + "/" + node + "/status", type=interface,
            qos=dict(reliability="best_effort", durability="volatile", depth=1),
            max_rate_hz=2, stale_after_seconds=1, max_serialized_bytes=16384, max_json_bytes=8192, fields=fields))
        if active_modes is not None:
            topics[-1]["active_modes"] = active_modes
    status("camera", "Acquisition", "camera", "rgbd_camera_interfaces/msg/Status",
        ["state", "detail", "backend", "source_id", "generation", "frames", "rejected_pairs", "sequence_gaps",
         "last_acquisition_ns", "clock_domain", "observed_ns", "last_skew_ns", "pairing_tolerance_ns"])
    odometry_modes = [mode["id"] for mode in modes if mode["selections"].get("odometry", "off") != "off"]
    if odometry_modes:
        status("odometry", "Odometry health", "odometry", "visual_odometry_interfaces/msg/Status",
               ["state", "reason", "mode", "source_id", "camera_generation", "estimator_generation", "association_epoch",
                "calibration_id", "configuration_id", "clock_domain", "observed_ns", "expires_after_ns",
                "last_output_ns", "visual_support_known", "covariance_known", "estimates"], odometry_modes)
    overlay_choices = [dict(id="rgb", label="Camera RGB", topic=namespace + "/camera/rgb/image_rect")]
    lucid_models = {identity: [] if detection == "zed_onnx" else model_names(model)
                    for identity, (_, model, _, detection) in admitted.items()}
    for model, label in (("cones", "Cones"), ("coco", "COCO 80")):
        active_modes = [identity for identity, models in lucid_models.items() if model in models]
        if not active_modes:
            continue
        node = "detector_" + model
        status(model, label + " inference", node, "rgbd_object_detector_interfaces/msg/Status",
            ["state", "detail", "model_id", "model_profile_sha256", "engine_sha256", "generation", "processed", "replaced",
             "stale", "rejected", "failures", "last_source_age_ns", "last_inference_ns", "processing", "pending", "observed_ns"], active_modes)
        status(model + "_overlay", label + " presentation", node, "rgbd_object_detector_interfaces/msg/Status",
            ["overlay_enabled", "overlay_state", "overlay_detail", "overlay_processing", "overlay_pending", "overlay_rendered",
             "overlay_replaced", "overlay_stale", "overlay_superseded", "overlay_no_consumers", "overlay_failures", "overlay_last_render_ns"], active_modes)
        overlay_choices.append(dict(id=model, label=label, topic=namespace + "/" + node + "/overlay/image", active_modes=active_modes))
        track_modes = [identity for identity, (_, selection, _, detection) in admitted.items()
                       if detection != "off" and model in model_names(selection)]
        if track_modes:
            topics.append(dict(id=model + "_tracks", label=label + " ZED tracking", unit_id="perception",
                node=namespace + "/camera", name=f"{namespace}/camera/{model}/tracks",
                type="rgbd_object_detector_interfaces/msg/ObjectTracks",
                qos=dict(reliability="best_effort", durability="volatile", depth=1),
                max_rate_hz=2, stale_after_seconds=1, max_serialized_bytes=65536, max_json_bytes=8192,
                fields=["state", "detail", "published_ns", "source_mode", "sdk_tracking_ready", "positional_processing"],
                active_modes=track_modes))
    dual_modes = [identity for identity, models in lucid_models.items() if len(models) == 2]
    if dual_modes:
        status("combined_overlay", "Combined presentation", "combined_overlay", "rgbd_object_detector_interfaces/msg/CombinedOverlayStatus",
            ["state", "detail", "generation", "matched", "rendered", "rejected", "expired", "evicted",
             "replaced", "superseded", "no_consumers", "failures", "retained", "pending", "processing", "last_render_ns"], dual_modes)
        overlay_choices.append(dict(id="combined", label="Combined", topic=namespace + "/combined_overlay/overlay/image", active_modes=dual_modes))
    video_config = graph["composition"]["units"]["video"]
    video_settings = dict(width=640, height=480, fps=video_config["maximum_fps"], mode="fixed", bitrate=2500000, min_bitrate=250000, max_bitrate=2500000, keyframe_interval=1.0)
    profile = dict(schema_version=1, robot_id=site["robot_id"], namespace=site["runtime_namespace"], units=[perception, video],
        ros=dict(schema_version=1, python="/usr/bin/python3", setup_scripts=["/opt/ros/jazzy/setup.bash", site["ros_setup"]],
            domain_id=site["ros_domain_id"], discovery="LOCALHOST", topics=topics, services=[]),
        av=dict(services=[dict(id="video", label="Camera and perception video", kind="media", unit_id="video",
            host=site["media_host"], udp_port=site["media_udp_port"], max_sessions=2, encoder=graph["platform"]["encoder"],
            source=dict(kind="ros", label="Selected camera and detector", owner_unit="perception",
                choices=overlay_choices, default_choice=video_config["default_choice"], domain_id=site["ros_domain_id"]),
            profiles=dict(observer=video_settings, teleop=video_settings))]))
    if graph["platform"]["encoder"] == "hardware":
        recorder = dict(id="recording", label="Event recording", requires_running=["perception"], public_logs=True,
            argv=["/bin/bash", wrapper, site["runtime_python"], "-m", "robot_runtime.recording", "--executable",
                str(release / "ros/install/lib/robot_runtime_recording/recording_node")],
            working_directory=str(work), environment=video_environment, stop=dict(signal="SIGINT", timeout_seconds=20),
            preparation=perception["preparation"])
        profile["units"].append(recorder)
        profile["recording"] = dict(unit_id="recording", source_unit_id="perception", overlays_by_mode={
            identity: models + (["combined"] if len(models) == 2 else []) for identity, models in lucid_models.items()})
    else:
        profile["units"].append(dict(id="recording", label="Event recording", available=False,
            unavailable_reason="Event recording currently requires the qualified hardware H.264 platform"))
    if "vehicle" in graph["composition"]["units"]:
        add_vehicle(profile, source["hardware"]["rc_car"], namespace, wrapper, work, environment)
    return profile


def add_vehicle(profile, pins, namespace, wrapper, work, environment):
    node = namespace + "/rc_car_interface"
    profile["units"].append(dict(id="vehicle", label="RC car interface",
        argv=["/bin/bash", wrapper, "/opt/ros/jazzy/bin/ros2", "launch", "rc_car_interface", "vehicle.launch.py",
              "namespace:=" + namespace, *[key + ":=" + pins[key] for key in ("device_id", "profile_id", "build_id")]],
        working_directory=str(work), environment=environment,
        stop=dict(signal="SIGINT", timeout_seconds=10), public_logs=True))
    profile["ros"]["topics"].append(dict(id="vehicle_status", label="RC car status", unit_id="vehicle",
        node=node, name=node + "/status", type="rc_car_interface/msg/VehicleStatus",
        qos=dict(reliability="best_effort", durability="volatile", depth=1),
        max_rate_hz=10, stale_after_seconds=.25, max_serialized_bytes=4096, max_json_bytes=4096,
        fields=["connected", "fresh", "connection", "session", "generation", "mode", "reason",
                "cancel_generation", "cancel_reason", "rc_quality", "drive_source", "steer_source",
                "drive_pwm_us", "steer_pwm_us", "pan_pwm_us", "status_age_ms"]))
    profile["ros"]["services"].append(dict(id="vehicle_mode", label="RC car mode request", unit_id="vehicle",
        node=node, name=node + "/set_runtime_mode", type="rc_car_interface/srv/SetRuntimeMode",
        request_fields=["stamp_ns", "session", "generation", "mode", "drive_choice", "steer_choice"],
        response_fields=["accepted", "result", "resulting_generation", "observed_fresh", "observed_mode",
                         "observed_generation"], success_field="accepted", timeout_seconds=1))


def render(site_path, release, output, *, root=None, check_paths=True):
    from robot_runtime.profile import validate
    graph = load(site_path, root)
    profile = build_profile(graph, site_path, release, output)
    validated, revision = validate(profile, check_paths=check_paths)
    with Path(output).open("x") as stream:
        stream.write(json.dumps(validated, indent=2) + "\n")
    return revision
