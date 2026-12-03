"""Configuration boundaries; no ROS, IPC or devices required."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
import json
from pathlib import Path
import shutil
import tempfile
import sys
import unittest

from robot_deployment.configuration import (ConfigurationError, Inputs, definition_root, encoded,
                                            digest, load, parameters, structure_identity, within)
from robot_deployment.preparation import effective, prepare, recording_settings
from robot_deployment.profile import build_profile
from robot_runtime.prepared import execute, freeze, load as read_prepared
from robot_runtime.profile import validate


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.work = Path(self.temporary.name)
        self.root = self.work / "definitions"
        shutil.copytree(definition_root(), self.root, ignore=shutil.ignore_patterns(".git", "__pycache__", "build", "*.egg-info", "dist"))
        self.site = Inputs().read(self.root / "config/site.example.yaml")
        self.site["storage"] = dict(installation_root=str(self.work / "installation"), data_root=str(self.work / "data"))
        self.student = self.work / "student"
        (self.student / "config").mkdir(parents=True)
        self.site["workspaces"] = dict(student=str(self.student))
        self.path = self.work / "site.yaml"
        self.save()

    def tearDown(self):
        for item in self.work.rglob("*"):
            if item.is_dir():
                item.chmod(0o700)
            elif not item.is_symlink():
                item.chmod(0o600)
        self.temporary.cleanup()

    def save(self):
        self.path.write_bytes(encoded(self.site))

    def graph(self):
        return load(self.path, self.root)

    def request(self, text):
        (self.student / "config/requests.yaml").write_text(text)

    def test_default_and_allowed_request(self):
        self.assertEqual(parameters(self.graph())[0]["detector_cones"]["score_threshold"], .5)
        self.request("cones_score_threshold: 0.65\n")
        nodes, requests = parameters(self.graph())
        self.assertEqual(nodes["detector_cones"]["score_threshold"], .65)
        self.assertEqual(nodes["detector_cones"]["max_detections"], 20)
        self.assertEqual(len(requests), 1)

    def test_unknown_request_type_and_bound(self):
        for text in ("max_detections: 3", "cones_score_threshold: true", "cones_score_threshold: 0.95", "cones_score_threshold: .nan"):
            with self.subTest(text=text), self.assertRaises(ConfigurationError):
                self.request(text)
                parameters(self.graph())

    def test_duplicate_alias_and_unknown_site(self):
        for text in ("x: 1\nx: 2", "x: &value [1]\ny: *value"):
            self.path.write_text(text)
            with self.assertRaises(ConfigurationError):
                Inputs().read(self.path)
        self.site["models"] = {}
        self.save()
        with self.assertRaises(ConfigurationError):
            self.graph()

    def test_unsupported_schema_and_wrong_backend(self):
        self.site["schema_version"] = True
        self.save()
        with self.assertRaises(ConfigurationError):
            self.graph()
        self.site["schema_version"] = 1
        self.site["camera_profiles"]["oak"] = "d455-30"
        self.save()
        with self.assertRaises(ConfigurationError):
            self.graph()

    def test_relative_boundaries_include_symlinks(self):
        outside = self.work / "outside"
        outside.mkdir()
        (self.root / "outside-link").symlink_to(outside)
        for path in ("../outside", "/tmp/outside", "outside-link/request.yaml"):
            with self.subTest(path=path), self.assertRaises(ConfigurationError):
                within(self.root, path)

    def test_one_read_for_each_authority(self):
        inputs = Inputs()
        graph = load(self.path, self.root, inputs=inputs)
        self.site["robot_id"] = "changed"
        self.save()
        self.assertEqual(inputs.read(self.path)["robot_id"], "car-02")
        self.assertEqual(graph["site"]["robot_id"], "car-02")
        self.assertEqual(len(inputs.sources), len({item["path"] for item in inputs.sources}))

    def test_eight_modes_mount_and_default_discovery(self):
        graph = self.graph()
        profile = build_profile(graph, self.path, self.work / "release", self.work / "runtime.json")
        checked, revision = validate(profile, check_paths=False)
        self.assertTrue(revision)
        unit = next(unit for unit in checked["units"] if unit["id"] == "perception")
        modes = unit["launch_modes"]
        self.assertCountEqual((mode["id"] for mode in modes), (
            "oak-camera", "oak-cones", "oak-coco", "oak-both",
            "d455-camera", "d455-cones", "d455-coco", "d455-both",
        ))
        for mode in modes:
            value = effective(self.graph(), self.work / "release", mode["id"], check_artifacts=False)
            self.assertEqual(value["nodes"]["camera"]["device_id"], "")
            self.assertEqual(value["nodes"]["camera"]["optical_frame"], "front_camera_optical")
            self.assertEqual(value["mount"]["parent_frame"], "base_link")
            self.assertEqual((value["nodes"]["camera"]["width"],value["nodes"]["camera"]["height"]),(1280,720))
            if mode["id"].endswith("camera"):
                self.assertEqual(value["selected_models"],[])
        self.assertEqual(unit["default_launch_mode"], "oak-both")

    def test_explicit_identity_is_variant_scoped(self):
        before = structure_identity(self.graph())
        self.site["hardware"]["front_camera"]["device_ids"] = {"oak_d_rvc2": "selected-camera"}
        self.save()
        self.assertEqual(structure_identity(self.graph()), before)
        oak = effective(self.graph(), self.work, "oak-cones", check_artifacts=False)
        d455 = effective(self.graph(), self.work, "d455-cones", check_artifacts=False)
        self.assertEqual(oak["nodes"]["camera"]["device_id"], "selected-camera")
        self.assertEqual(d455["nodes"]["camera"]["device_id"], "")

    def select_zed(self, *, tracking=False):
        self.site["hardware"]["front_camera"].update(variant="zed_2i", device_ids={"zed_2i": "12345678"},
            zed_video_usb_serial="OV580", zed_video_usb_port="2-1.3",
            zed_resources=str(self.work / "offline"), zed_detection_presets=tracking,
            zed_onnx_models=["cones", "coco"] if tracking else [])
        self.save()

    def test_gen3_bench_modes_and_frozen_camera_owner(self):
        self.select_zed(tracking=True)
        self.site["visual_odometry"] = dict(enabled=True, backend="docker", zed_gen3_bench=True)
        self.site["camera_profiles"] = {"zed": "zed-720p30-neural-gpu"}
        self.save()
        graph, release = self.graph(), self.work / "release"
        profile, _ = validate(build_profile(graph, self.path, release, self.work / "runtime.json"), check_paths=False)
        unit = profile["units"][0]
        self.assertEqual(unit["default_launch_mode"], "zed-both")
        self.assertFalse(any("docker" in entry for entry in unit["launch_modes"]))
        for mode in ("vo", "vio"):
            snapshot = effective(graph, release, "zed-both-" + mode, check_artifacts=False)
            camera, estimator = snapshot["nodes"]["camera"], snapshot["odometry"]
            self.assertEqual(camera["zed_odometry_mode"], mode)
            self.assertFalse(camera.get("publish_stereo") or camera["enable_imu"])
            self.assertEqual(estimator["backend"], "zed_sdk")
            self.assertEqual(estimator["config"]["source_id"], "zed:12345678")
            self.assertEqual(estimator["config"]["timing_reference"], "zed_sdk_image")
            self.assertEqual(estimator["config"]["frames"]["optical"], camera["optical_frame"])
        self.assertIsNone(effective(graph, release, "zed-both-lucid-tracking", check_artifacts=False)["odometry"])
        self.site["camera_profiles"]["zed"] = "zed-720p30-neural-light-gpu"
        self.save()
        with self.assertRaisesRegex(ConfigurationError, "GEN_3 bench"):
            self.graph()

    def test_zed_catalog_preparation_and_replacement_boundary(self):
        self.select_zed()
        release = self.work / "release"
        graph = self.graph()
        profile, _ = validate(build_profile(graph, self.path, release, self.work / "runtime.json"), check_paths=False)
        unit = profile["units"][0]
        self.assertEqual(unit["default_launch_mode"], "zed-both")
        self.assertEqual(len(unit["launch_modes"]), 12)
        self.assertEqual(unit["environment"]["ZED_DIR"], str(release / "build/zed-session"))
        self.assertEqual(unit["environment"]["HOME"], unit["environment"]["ZED_DIR"])
        self.assertNotIn("HOME", next(item for item in profile["units"] if item["id"] == "recording")["environment"])
        self.assertIn(str(release / "sdk/zed/lib"), unit["environment"]["LD_LIBRARY_PATH"].split(":"))
        self.assertEqual(profile["recording"]["overlays_by_mode"]["zed-both"], ["cones", "coco", "combined"])
        source = effective(graph, release, "zed-both", check_artifacts=False)
        self.assertIsNone(source["odometry"])
        camera = source["nodes"]["camera"]
        self.assertEqual((camera["backend"], camera["device_id"]), ("zed", "12345678"))
        self.assertEqual((camera["width"], camera["height"], camera["fps"]), (1280, 720, 30.0))
        self.assertEqual((camera["zed_depth_mode"], camera["zed_depth_device"], camera["zed_capture_fps"]), ("NEURAL", "GPU", 30))
        self.assertNotIn("outputs", camera)
        self.assertNotIn("timestamp_events", camera)
        with self.assertRaisesRegex(ConfigurationError, "unsupported perception mode"):
            effective(graph, release, "zed-both-vio", check_artifacts=False)
        with self.assertRaisesRegex(ConfigurationError, "Install the selected ZED SDK"):
            effective(graph, release, "zed-camera")
        identity = structure_identity(graph)
        self.site["hardware"]["front_camera"]["device_ids"]["zed_2i"] = "87654321"
        self.save()
        self.assertNotEqual(structure_identity(self.graph()), identity)
        self.site["hardware"]["front_camera"]["device_ids"]["zed_2i"] = "not-numeric"
        self.save()
        with self.assertRaisesRegex(ConfigurationError, "decimal SDK serial"):
            self.graph()

    def test_experimental_zed_presets_select_truthful_outputs(self):
        self.select_zed(tracking=True)
        release = self.work / "release"
        graph = self.graph()
        profile, _ = validate(build_profile(graph, self.path, release, self.work / "runtime.json"), check_paths=False)
        modes = {mode["id"]: mode for mode in profile["units"][0]["launch_modes"]}
        self.assertEqual(len(modes), 17)
        self.assertEqual(modes["zed-coco-onnx"]["selections"]["detection"], "zed_onnx")
        self.assertNotIn("zed-both-onnx", modes)
        native = effective(graph, release, "zed-coco-onnx", check_artifacts=False)
        self.assertEqual(native["selected_models"], [])
        self.assertEqual(native["nodes"]["camera"]["zed_detection_model_paths"], [str(release / "build/zed-session/onnx/coco.onnx")])
        self.assertNotIn("zed_detection_box_topics", native["nodes"]["camera"])
        self.assertEqual(profile["recording"]["overlays_by_mode"]["zed-coco-onnx"], [])
        external = effective(graph, release, "zed-both-lucid-tracking", check_artifacts=False)
        self.assertEqual(external["selected_models"], ["cones", "coco"])
        camera = external["nodes"]["camera"]
        self.assertEqual(camera["zed_detection_box_topics"],
                         ["/perception/detector_cones/capture_detections", "/perception/detector_coco/capture_detections"])
        self.assertEqual(camera["zed_detection_track_topics"],
                         ["/perception/camera/cones/tracks", "/perception/camera/coco/tracks"])
        self.assertNotIn("zed_detection_model_paths", camera)

    def test_zed_dedicated_site_excludes_legacy_modes_and_sdk_paths(self):
        self.select_zed()
        self.site["camera_profiles"] = {"zed": "zed-720p30-neural-light-gpu"}
        self.save()
        release = self.work / "release"
        graph = self.graph()
        profile, _ = validate(build_profile(graph, self.path, release, self.work / "runtime.json"), check_paths=False)
        unit = profile["units"][0]
        self.assertEqual(len(unit["launch_modes"]), 4)
        self.assertEqual(unit["environment"]["LD_LIBRARY_PATH"], str(release / "sdk/zed/lib"))
        from robot_deployment.components import ros_cmake_args
        args = ros_cmake_args(release, families=("zed",))
        self.assertIn("-DRGBD_CAMERA_ENABLE_OAK=OFF", args)
        self.assertIn("-DRGBD_CAMERA_ENABLE_REALSENSE=OFF", args)
        self.assertIn("-DRGBD_CAMERA_ENABLE_ZED=ON", args)
        self.assertIn(f"-DNLOHMANN_JSON_INCLUDE_DIR={release}/sdk/json/include", args)

    def test_grouped_final_parameters(self):
        self.site["camera_profiles"]["d455"] = "d455-60"
        self.save()
        path = self.root / "parameters/perception.yaml"
        document = Inputs().read(path)
        document["nodes"]["camera"].update(fps=60., pairing_tolerance_ms=10.)
        path.write_bytes(encoded(document))
        with self.assertRaisesRegex(ConfigurationError, "half a frame"):
            effective(self.graph(), self.work, "d455-both", check_artifacts=False)

    def test_camera_timestamp_policy_reaches_frozen_parameters(self):
        path = self.root / "parameters/perception.yaml"
        document = Inputs().read(path)
        for policy in ("recover", "strict"):
            document["nodes"]["camera"]["timestamp_policy"] = policy
            path.write_bytes(encoded(document))
            candidate = prepare(self.path, self.work, "perception", "revision", "oak-both",
                                root=self.root, check_artifacts=False)
            runtime = self.work / policy
            runtime.mkdir()
            frozen = freeze(candidate, runtime, "perception", "revision", "oak-both")
            _, files = read_prepared(frozen)
            ros = json.loads(files["ros-parameters"])
            self.assertEqual(ros["/perception/camera"]["ros__parameters"]["timestamp_policy"], policy)
        for invalid in (True, 1, "retime", [], None):
            with self.subTest(policy=invalid), self.assertRaisesRegex(ConfigurationError, "timestamp_policy"):
                document["nodes"]["camera"]["timestamp_policy"] = invalid
                path.write_bytes(encoded(document))
                parameters(self.graph())

    def test_runtime_snapshot_survives_source_edits(self):
        self.request("cones_score_threshold: 0.6")
        candidate = prepare(self.path, self.work, "perception", "revision", "oak-both", root=self.root, check_artifacts=False)
        runtime = self.work / "runtime"
        runtime.mkdir()
        frozen = freeze(candidate, runtime, "perception", "revision", "oak-both")
        self.request("cones_score_threshold: 0.9")
        manifest, files = read_prepared(frozen)
        value = json.loads(files["effective"])
        self.assertEqual(value["nodes"]["detector_cones"]["score_threshold"], .6)
        ros = json.loads(files["ros-parameters"])
        self.assertEqual(ros["/perception/detector_cones"]["ros__parameters"]["score_threshold"], .6)
        self.assertEqual(manifest["mode"], "oak-both")

    def test_structural_edit_requires_stopped_maintenance(self):
        identity = structure_identity(self.graph())
        self.site["ros"]["domain_id"] += 1
        self.save()
        with self.assertRaisesRegex(ConfigurationError, "Structural"):
            prepare(self.path, self.work, "perception", "revision", "oak-both", root=self.root,
                    expected_structure=identity, check_artifacts=False)

    def test_recording_uses_frozen_source_and_atomic_overlay_topics(self):
        candidate = prepare(self.path, self.work, "perception", "revision", "oak-both", root=self.root, check_artifacts=False)
        runtime = self.work / "runtime"
        runtime.mkdir()
        frozen = freeze(candidate, runtime, "perception", "revision", "oak-both")
        self.site["camera_profiles"]["oak"] = "oak-30"
        self.save()
        for overlay, node in (("cones", "detector_cones"), ("coco", "detector_coco"), ("combined", "combined_overlay")):
            value = recording_settings(self.graph(), dict(source_prepared=frozen, source_unit_id="perception",
                source_run_id="source-run", source_mode="oak-both", options=dict(outputs=["annotated"], overlay=overlay)))
            self.assertEqual((value["source"]["width"], value["source"]["height"]), (1280, 720))
            self.assertEqual(value["source"]["overlay_topic"], "/perception/" + node + "/overlay/frame")
        target = dict(unit_id="recording", config_revision="revision", mode=None,
            working_directory=str(self.work), environment={"PATH": "/usr/bin:/bin"},
            recording=dict(source_prepared=frozen, source_unit_id="perception", source_run_id="source-run",
                source_mode="oak-both", options=dict(outputs=["rgb"])),
            preparation=dict(timeout_seconds=5, argv=[sys.executable, "-m", "robot_deployment.preparation",
                "--site", str(self.path), "--release", str(self.work), "--definitions", str(self.root)]))
        result = execute(target)
        self.assertIsNone(result["mode"])
        self.assertEqual(result["unit_id"], "recording")

    def test_missing_artifact_fails_before_candidate(self):
        with self.assertRaisesRegex(ConfigurationError, "Missing installed"):
            prepare(self.path, self.work, "perception", "revision", "oak-both", root=self.root)
        self.assertFalse((self.work / "data/deployment/prepared").exists())

    def artifacts(self):
        for name in ("cones", "coco"):
            directory = self.work / "models" / name
            directory.mkdir(parents=True)
            (directory / "model.engine").write_bytes(b"synthetic engine")
            (directory / "profile.json").write_bytes(b"synthetic descriptor")
            (directory / "model.engine.json").write_bytes(encoded(dict(schema_version=2,
                engine_sha256=digest(b"synthetic engine"), profile_sha256=digest(b"synthetic descriptor"))))

    def test_corrupt_artifact_rejected_before_candidate(self):
        self.artifacts()
        (self.work / "models/cones/model.engine").write_bytes(b"changed")
        with self.assertRaisesRegex(ConfigurationError, "engine hash mismatch"):
            prepare(self.path, self.work, "perception", "revision", "oak-both", root=self.root)
        self.assertFalse((self.work / "data/deployment/prepared").exists())

    def test_installed_preparer_through_runtime_worker(self):
        self.artifacts()
        target = dict(unit_id="perception", config_revision="revision", mode="d455-both",
            working_directory=str(self.work), environment={"PATH": "/usr/bin:/bin"},
            preparation=dict(timeout_seconds=5, argv=[sys.executable, "-m", "robot_deployment.preparation",
                "--site", str(self.path), "--release", str(self.work), "--definitions", str(self.root),
                "--expected-structure", structure_identity(self.graph())]))
        result = execute(target)
        self.assertEqual(result["mode"], "d455-both")
        self.assertEqual(result["unit_id"], "perception")


if __name__ == "__main__":
    unittest.main()
