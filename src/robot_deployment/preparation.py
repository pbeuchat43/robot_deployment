"""Validate editable startup inputs before handing a candidate to runtime."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import argparse
import json
import os
from pathlib import Path
import sys
import uuid

from .configuration import (load, parameters, require, structure_identity, validate_parameters,
                            validate_zed_profile, encoded, digest, file_digest, CAMERA_PROFILE_METADATA,
                            VARIANTS, ZED_PROFILE_PARAMETERS)


def effective(graph, release, mode, *, check_artifacts=True):
    from .odometry import configure, model_names, modes
    admitted_modes = modes(graph)
    require(mode in admitted_modes, "Unknown or unsupported perception mode")
    family, model, odometry, detection = admitted_modes[mode]
    models = model_names(model)
    selected = [] if detection == "zed_onnx" else models
    nodes, admitted = parameters(graph)
    profile_name = graph["site"]["camera_profiles"][family]
    profile = graph["cameras"]["profiles"][profile_name]
    camera = dict(graph["cameras"]["defaults"], **profile)
    for key in CAMERA_PROFILE_METADATA:
        camera.pop(key, None)
    camera.update(nodes["camera"])
    camera["publish_images"] = True  # Camera-only live viewing; publication follows subscriber demand.
    zed = camera["backend"] == "zed"
    backend_parameters = ("backend", *ZED_PROFILE_PARAMETERS) if zed else ("backend",)
    validate_parameters(dict(nodes, camera={key: value for key, value in camera.items() if key not in backend_parameters}))
    variant = next(key for key, value in VARIANTS.items() if value == family)
    hardware = graph["site"]["hardware"]["front_camera"]
    camera["device_id"] = hardware["device_ids"].get(variant, "")
    zed_usb = None
    if zed:
        validate_zed_profile(camera, profile_name)
        from .zed import settings_path, verify_artifacts
        camera["zed_settings_path"] = str(settings_path(release))
        zed_usb = dict(serial=camera["device_id"], video_serial=hardware["zed_video_usb_serial"],
                       video_port=hardware["zed_video_usb_port"])
        camera["zed_video_usb_serial"] = hardware["zed_video_usb_serial"]
        camera["zed_video_usb_port"] = hardware["zed_video_usb_port"]
        if check_artifacts:
            verify_artifacts(graph, release)
    else:
        require((camera["width"], camera["height"]) in ((1280,720),(640,360),(640,640 if camera["backend"]=="oak" else 480)), "Camera dimensions do not match the selected backend")
    if camera['backend'] == 'realsense' and camera['height'] == 360:
        camera.update(depth_width=640, depth_height=480)
    mount = graph["robot_model"]["mounts"]["front_camera"]
    camera["optical_frame"] = mount["optical_frame"]
    estimator = configure(graph, release, camera, profile, odometry, mount,
                          check_available=check_artifacts) if odometry != "off" else None
    nodes["camera"] = camera
    for selected_model in selected:
        paths = dict(engine_path=str(Path(release) / "models" / selected_model / "model.engine"),
                     model_profile=str(Path(release) / "models" / selected_model / "profile.json"))
        if check_artifacts:
            for path in paths.values():
                require(Path(path).is_file(), f"Missing installed model artifact: {path}; complete installation first")
            manifest_path = Path(paths["engine_path"] + ".json")
            require(manifest_path.is_file(), "Missing engine compatibility manifest")
            manifest = graph["inputs"].read(manifest_path)
            require(manifest.get("schema_version") == 2, "Unsupported engine compatibility manifest")
            require(file_digest(paths["engine_path"]) == manifest.get("engine_sha256"), "Installed engine hash mismatch")
            require(file_digest(paths["model_profile"]) == manifest.get("profile_sha256"), "Installed descriptor hash mismatch")
        nodes["detector_" + selected_model].update(paths, publish_overlay=True, overlay_spatial=True)
    if detection != "off":
        namespace = "/" + graph["site"]["ros"]["namespace"]
        paths = [Path(release) / "models" / name / "profile.json" for name in models]
        if check_artifacts:
            bridge = Path(release) / "ros/install/lib/librgbd_detector_zed_bridge.so"
            require(bridge.is_file(), "Install the ZED detection bridge before preparing this preset")
        camera.update(zed_detection_mode=detection, zed_detection_model_profiles=list(map(str, paths)),
                      zed_detection_track_topics=[f"{namespace}/camera/{name}/tracks" for name in models])
        if detection == "lucid_tracking":
            camera.update(zed_detection_box_topics=[f"{namespace}/detector_{name}/capture_detections" for name in models],
                          zed_detection_wait_ms=30)
        else:
            from .zed import native_model_path, verify_native_optimization
            inputs = [native_model_path(release, name) for name in models]
            if check_artifacts:
                for name, model_path, model_profile in zip(models, inputs, paths, strict=True):
                    require(model_path.is_file() and model_profile.is_file(), "Missing installed ZED ONNX model or profile")
                    model_sha256 = graph["sources"]["models"][name]["onnx_sha256"]
                    require(file_digest(model_path) == model_sha256, "Installed ZED ONNX hash mismatch")
                    verify_native_optimization(graph, release, name)
                    manifest = graph["inputs"].read(model_profile.parent / "model.engine.json")
                    require(manifest.get("schema_version") == 2 and file_digest(model_profile) == manifest.get("profile_sha256"),
                            "Installed ZED ONNX profile hash mismatch")
            camera["zed_detection_model_paths"] = list(map(str, inputs))
    nodes["combined_overlay"].update(overlay_spatial=True)
    result = dict(schema_version=1, namespace=graph["site"]["ros"]["namespace"], mode=mode, selected_models=selected,
                  nodes=nodes, mount=mount, geometry=graph["robot_model"]["geometry"], odometry=estimator,
                  provenance=dict(sources=list(graph["inputs"].sources), requests=admitted,
                                  structure_sha256=structure_identity(graph)))
    if zed_usb:
        result["zed_usb"] = zed_usb
    return result


def prepare(site_path, release, unit, revision, mode, *, root=None, expected_structure=None, check_artifacts=True):
    require(unit in ("perception", "recording"), "Unsupported prepared unit")
    graph = load(site_path, root)
    if expected_structure:
        require(structure_identity(graph) == expected_structure,
                "Structural configuration changed; render/select a new profile during stopped maintenance")
    snapshot = (effective(graph, release, mode, check_artifacts=check_artifacts) if unit == "perception"
                else recording_settings(graph, json.loads(os.environ["ROBOT_RUNTIME_PREPARE_RECORDING"])))
    destination = Path(graph["site"]["storage"]["data_root"]) / "deployment/prepared" / uuid.uuid4().hex
    destination.mkdir(parents=True, mode=0o700)
    if unit == "perception":
        ros = {"/" + snapshot["namespace"] + "/" + node: {"ros__parameters": values} for node, values in snapshot["nodes"].items()}
        values = (("effective", snapshot), ("ros-parameters", ros))
        if snapshot["odometry"]:
            values += (("odometry", snapshot["odometry"]["config"]),)
    else:
        values = (("recording", snapshot),)
    files = []
    for name, value in values:
        raw = encoded(value)
        path = destination / name
        with path.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        path.chmod(0o400)
        files.append(dict(name=name, path=str(path), sha256=digest(raw)))
    destination.chmod(0o500)
    return dict(schema_version=1, unit_id=unit, config_revision=revision, mode=mode or None, inputs=files)


def recording_settings(graph, admitted):
    from robot_runtime.prepared import load as load_prepared
    from robot_runtime.recording import options
    selected = options(admitted["options"])
    manifest, inputs = load_prepared(admitted["source_prepared"])
    require(manifest["unit_id"] == admitted["source_unit_id"] and manifest["mode"] == admitted["source_mode"], "Source snapshot does not match admitted run")
    source = json.loads(inputs["effective"])
    camera = source["nodes"]["camera"]
    models = source["selected_models"]
    namespace = "/" + source["namespace"]
    identity = camera["backend"] + ":" + camera["device_id"] if camera["device_id"] else ""
    resolved = dict(unit_id=admitted["source_unit_id"], run_id=admitted["source_run_id"], mode=admitted["source_mode"],
        backend=camera["backend"], source_id=identity, width=camera["width"], height=camera["height"], frame_topic=namespace + "/camera/frames")
    if "overlay" in selected:
        overlay = selected["overlay"]
        require((set(models) == {"cones", "coco"}) if overlay == "combined" else overlay in models, "Selected overlay is not in the source snapshot")
        node = "combined_overlay" if overlay == "combined" else "detector_" + overlay
        resolved.update(overlay_topic=namespace + "/" + node + "/overlay/frame", overlay_kind="combined" if overlay == "combined" else "single")
    return dict(schema_version=1, **graph["site"]["recording"], **selected, source=resolved,
        source_prepared_identity=admitted["source_prepared"]["identity"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--release", type=Path, required=True)
    parser.add_argument("--definitions", type=Path)
    parser.add_argument("--expected-structure")
    args = parser.parse_args(argv)
    try:
        candidate = prepare(args.site, args.release,
            os.environ["ROBOT_RUNTIME_PREPARE_UNIT"], os.environ["ROBOT_RUNTIME_PREPARE_REVISION"],
            os.environ["ROBOT_RUNTIME_PREPARE_MODE"], root=args.definitions, expected_structure=args.expected_structure)
        print(json.dumps(candidate))
        return 0
    except (ValueError, OSError, KeyError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
