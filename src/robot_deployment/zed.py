"""Private ZED SDK staging and serial-scoped software preflight."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
from hashlib import file_digest as hashlib_digest, md5
import os
from pathlib import Path
import shutil
import tempfile

from .artifacts import download
from .configuration import file_digest, require, within
from .records import write_json


def sdk_prefix(release):
    return Path(release) / "sdk/zed"


def session_prefix(release):
    # The SDK may update its timing cache and logs during normal capture.
    return Path(release) / "build/zed-session"


def settings_path(release):
    return session_prefix(release) / "settings"


def selection(graph):
    site = graph["site"]
    camera = site["hardware"]["front_camera"]
    profile = graph["cameras"]["profiles"][site["camera_profiles"]["zed"]]
    pin = graph["sources"]["dependencies"]["zed"]
    return camera, profile, pin


def stage(graph, release, cache, command):
    camera, profile, pin = selection(graph)
    require(pin["version"] == "5.6.0" and graph["platform"]["l4t"] == pin["l4t"],
            "ZED SDK is pinned for JetPack 7.2.1 / L4T 39.2.1")
    installer = download(pin["url"], pin["installer_sha256"], cache)
    prefix = sdk_prefix(release)
    command(["/bin/sh", installer, "--noexec", "--target", prefix])
    require((prefix / "include/sl/Camera.hpp").is_file() and
            (prefix / "lib/libsl_zed.so").is_file(), "Pinned ZED SDK extraction is incomplete")
    staging = Path(camera["zed_resources"]).resolve()
    calibration = "settings/SN" + camera["device_ids"]["zed_2i"] + ".conf"
    resources = ("neural_depth_5.9.model2", "neural_depth_light_5.11.model2")
    if profile["zed_depth_device"] == "PVA":
        resources += ("neural_depth_light_accel_5.13.model2",)
    tracking = camera["zed_detection_presets"] or graph["site"].get("visual_odometry", {}).get("zed_gen3_bench", False)
    if tracking:
        resources += ("positional_tracking_2.3.model2",)
    (prefix / "settings").mkdir(exist_ok=True)
    copy_input(staging, prefix, calibration)
    files = [calibration]
    for name in resources:
        relative = "resources/" + name
        if not (prefix / relative).is_file():
            copy_input(staging, prefix, relative)
        require(file_digest(prefix / relative) == pin["models"][name],
                "ZED neural model hash differs from its source pin: " + name)
        files.append(relative)
    engine_bundle = None
    if profile["zed_depth_device"] == "GPU":
        engine_bundle = pin["engine_bundles"][profile["zed_depth_mode"]]
        directory = within(staging, "resources")
        engines = sorted(directory.glob(engine_bundle + "_optimized-*"))
        require(len(engines) == 1, "Stage one optimized ZED engine for the selected profile and host")
        relative = "resources/" + engines[0].name
        copy_input(staging, prefix, relative)
        files.append(relative)
    if tracking:
        tracking_engines = sorted(within(staging, "resources").glob(".positional_tracking_2.3*_optimized-*"))
        for engine in tracking_engines:
            relative = "resources/" + engine.name
            copy_input(staging, prefix, relative)
            files.append(relative)
    manifest = dict(schema_version=1, sdk_version=pin["version"], installer_sha256=pin["installer_sha256"],
        camera_profile=graph["site"]["camera_profiles"]["zed"], depth_mode=profile["zed_depth_mode"],
        depth_device=profile["zed_depth_device"], capture_fps=profile["zed_capture_fps"],
        output_fps=profile["fps"], depth_fill=False, depth_stabilization=0, engine_bundle=engine_bundle,
        sdk_tracking_model="GEN_3" if tracking else None,
        artifacts={name: file_digest(prefix / name) for name in files})
    write_json(prefix / "zed-installation.json", manifest)


def copy_input(source, target, relative):
    path = source / relative
    require(not path.is_symlink() and within(source, relative) == path and
            path.is_file() and path.stat().st_size > 0, "Missing regular offline ZED input: " + relative)
    shutil.copyfile(path, target / relative)


def verify_artifacts(graph, release, *, check_session=True):
    camera, profile, pin = selection(graph)
    prefix = sdk_prefix(release)
    path = prefix / "zed-installation.json"
    require(path.is_file(), "Install the selected ZED SDK and offline inputs before preparing this mode")
    manifest = graph["inputs"].read(path)
    serial = camera["device_ids"]["zed_2i"]
    require(manifest.get("schema_version") == 1 and manifest["sdk_version"] == pin["version"] and
            manifest["installer_sha256"] == pin["installer_sha256"] and
            manifest["camera_profile"] == graph["site"]["camera_profiles"]["zed"] and
            manifest["depth_mode"] == profile["zed_depth_mode"] and manifest["depth_device"] == profile["zed_depth_device"]
            and manifest["capture_fps"] == profile["zed_capture_fps"] and
            f"settings/SN{serial}.conf" in manifest["artifacts"], "Installed ZED selection differs from this site")
    if graph["site"].get("visual_odometry", {}).get("zed_gen3_bench"):
        model = "positional_tracking_2.3.model2"
        require(manifest.get("sdk_tracking_model") == "GEN_3" and
                manifest["artifacts"].get("resources/" + model) == pin["models"][model],
                "GEN_3 bench requires the pinned positional tracking model in the release")
    for relative, checksum in manifest["artifacts"].items():
        source = within(prefix, relative)
        require(source.is_file() and file_digest(source) == checksum, "Staged ZED artifact is missing or changed: " + relative)
        if check_session:
            runtime_input = within(session_prefix(release), relative)
            require(runtime_input.is_file() and file_digest(runtime_input) == checksum,
                    "ZED session artifact is missing or changed: " + relative)
    return manifest


def seed_session(release, manifest):
    prefix, target = sdk_prefix(release), session_prefix(release)
    target.mkdir(parents=True, exist_ok=True, mode=0o700)
    for directory in ("settings", "resources", ".log"):
        (target / directory).mkdir(exist_ok=True, mode=0o700)
    libraries = target / "lib"
    if not libraries.is_symlink():
        libraries.symlink_to(prefix / "lib", target_is_directory=True)
    require(libraries.resolve() == (prefix / "lib").resolve(), "ZED session library binding changed")
    for relative, checksum in manifest["artifacts"].items():
        destination = within(target, relative)
        seed_input(prefix / relative, destination, checksum)


def native_model_path(release, name):
    return session_prefix(release) / "onnx" / (name + ".onnx")


def optimize_native(graph, release, command):
    hardware = graph["site"]["hardware"]["front_camera"]
    models = hardware["zed_onnx_models"]
    private = Path(hardware["zed_resources"]).resolve()
    prefix, session = sdk_prefix(release), session_prefix(release)
    optimizer = Path(release) / "build/zed-optimize"
    source = graph["root"] / "tools/zed-optimize.cpp"
    command(["/usr/bin/c++", "-std=c++17", "-O2", "-isystem", prefix / "include", "-isystem",
             "/usr/local/cuda-13.2/include", source, "-L" + str(prefix / "lib"), "-lsl_zed", "-o", optimizer])
    environment = dict(os.environ, ZED_DIR=str(session),
                       LD_LIBRARY_PATH=":".join(filter(None, (str(prefix / "lib"), os.environ.get("LD_LIBRARY_PATH")))))
    destination = Path(release) / "zed-native"
    destination.mkdir()
    inventory = {}
    for name in models:
        source = Path(release) / "model-inputs" / (name + ".onnx")
        onnx = native_model_path(release, name)
        onnx.parent.mkdir(mode=0o700, exist_ok=True)
        checksum = graph["sources"]["models"][name]["onnx_sha256"]
        seed_input(source, onnx, checksum)
        with onnx.open("rb") as stream:
            # The SDK uses this content fingerprint in its cache filenames.
            # The installed ONNX and generated engine identities use SHA-256.
            cache_key = hashlib_digest(stream, lambda: md5(usedforsecurity=False)).hexdigest()
        engine_pattern = f".{name}_{cache_key}.model2_optimized-*"
        cached = sorted(within(private, "resources").glob(engine_pattern))
        require(len(cached) <= 1, f"Choose at most one prewarmed SDK cache for {name}")
        if cached:
            original = cached[0]
            require(not original.is_symlink() and original.is_file(), "Expected a regular SDK model cache file")
            seed_input(original, session / "resources" / original.name, file_digest(original))
        command([optimizer, onnx], env=environment)
        files = [path for path in (session / "resources").glob(engine_pattern)
                 if not path.is_symlink() and path.is_file()]
        require(len(files) == 1, f"Expected one reusable SDK-optimized engine for {name}, found {len(files)}")
        engine = files[0]
        relative = str(engine.relative_to(session))
        identity = file_digest(engine)
        installed = destination / relative
        installed.parent.mkdir(parents=True, exist_ok=True)
        seed_input(engine, installed, identity)
        artifacts = {relative: identity}
        inventory[name] = dict(onnx_sha256=checksum, artifacts=artifacts)
    write_json(destination / "manifest.json", dict(schema_version=1, sdk_version="5.6.0",
               optimizer_shape=[512, 512], gpu_id=0, models=inventory))


def native_optimization(graph, release, name):
    prefix = Path(release) / "zed-native"
    path = prefix / "manifest.json"
    require(path.is_file(), "Install optimized native ZED detector assets before preparing this preset")
    manifest = graph["inputs"].read(path)
    pin = graph["sources"]["models"][name]["onnx_sha256"]
    require(manifest.get("schema_version") == 1 and manifest.get("sdk_version") == "5.6.0"
            and manifest.get("optimizer_shape") == [512, 512] and manifest.get("gpu_id") == 0,
            "Native ZED optimization settings changed")
    manifest_model = manifest["models"].get(name, {})
    require(manifest_model.get("onnx_sha256") == pin and manifest_model.get("artifacts"),
            "Native ZED optimization does not match the selected ONNX model")
    return prefix, manifest_model


def seed_native_optimization(graph, release):
    for name in graph["site"]["hardware"]["front_camera"]["zed_onnx_models"]:
        prefix, model = native_optimization(graph, release, name)
        onnx = native_model_path(release, name)
        onnx.parent.mkdir(mode=0o700, exist_ok=True)
        seed_input(Path(release) / "model-inputs" / (name + ".onnx"), onnx, model["onnx_sha256"])
        for relative, identity in model["artifacts"].items():
            destination = within(session_prefix(release), relative)
            destination.parent.mkdir(parents=True, exist_ok=True)
            seed_input(within(prefix, relative), destination, identity)


def verify_native_optimization(graph, release, name):
    _, model = native_optimization(graph, release, name)
    for relative, identity in model["artifacts"].items():
        path = within(session_prefix(release), relative)
        require(path.is_file() and file_digest(path) == identity, "ZED native optimized engine is missing or changed")


def seed_input(source, destination, checksum):
    if not destination.exists():
        with tempfile.NamedTemporaryFile(dir=destination.parent) as output, source.open("rb") as stream:
            shutil.copyfileobj(stream, output)
            output.flush()
            os.fsync(output.fileno())
            require(file_digest(output.name) == checksum, "Staged ZED input changed during copy")
            os.link(output.name, destination)
    require(not destination.is_symlink() and destination.is_file() and file_digest(destination) == checksum,
            "ZED session artifact missing or changed: " + destination.name)


def sysfs_value(device, attribute):
    try:
        return (device / attribute).read_text().strip()
    except FileNotFoundError:
        return None


def preflight(serial, video_serial, video_port, *, sysfs=Path("/sys"), dev=Path("/dev")):
    """Verify both USB functions without opening devices or changing permissions."""
    usb = list((sysfs / "bus/usb/devices").glob("*"))

    def selected(devices, product, serial, label):
        matches = [device.resolve() for device in devices if
                   sysfs_value(device, "idVendor") == "2b03" and sysfs_value(device, "idProduct") == product and
                   sysfs_value(device, "serial") == serial]
        require(len(matches) == 1, f"Expected one ZED {label} with the selected USB serial, found {len(matches)}")
        return matches[0]

    def accessible(path):
        require(os.access(path, os.R_OK | os.W_OK), f"Runtime account needs read/write access to {path}")

    video = selected((sysfs / "bus/usb/devices" / video_port,), "f880", video_serial, "UVC function at the selected port")
    sensor = selected(usb, "f881", serial, "sensor controller")
    speed = sysfs_value(video, "speed")
    require(speed is not None and speed.isdecimal() and int(speed) >= 5000,
            "ZED 2i requires a SuperSpeed USB video connection")
    bus, device = (sysfs_value(sensor, key) for key in ("busnum", "devnum"))
    require(all(value and value.isdecimal() for value in (bus, device)), "ZED sensor controller USB address unavailable")
    accessible(dev / "bus/usb" / f"{int(bus):03}" / f"{int(device):03}")
    video_nodes = sorted(node.name for node in (sysfs / "class/video4linux").glob("video*")
                         if (node / "device").resolve().is_relative_to(video))
    require(len(video_nodes) >= 2, "ZED video and metadata nodes are unavailable")
    for name in video_nodes:
        accessible(dev / name)
    return any((node / "device").resolve().is_relative_to(sensor)
               for node in (sysfs / "class/hidraw").glob("hidraw*"))
