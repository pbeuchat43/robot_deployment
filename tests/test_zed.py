"""Software-only coverage for scoped USB checks and private SDK staging."""
# Copyright (c) 2026 Paul N. Beuchat. MIT License.
from hashlib import md5
import unittest
from unittest.mock import patch

from robot_deployment.configuration import ConfigurationError, file_digest
from robot_deployment.host_setup import script
from robot_deployment.zed import (native_model_path, optimize_native, preflight, sdk_prefix, seed_native_optimization,
                                  seed_session, session_prefix, settings_path, stage, verify_artifacts,
                                  verify_native_optimization)
import test_configuration


class ZedTests(unittest.TestCase):
    setUp = test_configuration.ConfigurationTests.setUp
    tearDown = test_configuration.ConfigurationTests.tearDown
    save = test_configuration.ConfigurationTests.save
    graph = test_configuration.ConfigurationTests.graph
    select_zed = test_configuration.ConfigurationTests.select_zed
    def test_private_stage_reuses_verified_assets_and_excludes_timing_cache(self):
        self.select_zed()
        self.site["visual_odometry"] = dict(enabled=True, backend="native", zed_gen3_bench=True)
        self.save()
        graph = self.graph()
        pin = graph["sources"]["dependencies"]["zed"]
        staging = self.work / "offline"
        calibration = staging / "settings/SN12345678.conf"
        calibration.parent.mkdir(parents=True)
        calibration.write_bytes(b"calibration fixture")
        engine = staging / "resources" / (pin["engine_bundles"]["NEURAL"] + "_optimized-test")
        engine.parent.mkdir()
        engine.write_bytes(b"optimized fixture")
        release = self.work / "release"
        prefix = sdk_prefix(release)
        fixture_models = ("neural_depth_5.9.model2", "neural_depth_light_5.11.model2", "positional_tracking_2.3.model2")

        def extract(argv):
            self.assertEqual(argv, ["/bin/sh", self.work / "installer", "--noexec", "--target", prefix])
            for relative in ("include/sl/Camera.hpp", "lib/libsl_zed.so", *("resources/" + name for name in fixture_models)):
                path = prefix / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(relative)
            pin["models"].update({name: file_digest(prefix / "resources" / name) for name in fixture_models})

        with patch("robot_deployment.zed.download", return_value=self.work / "installer") as download:
            stage(graph, release, self.work / "cache", extract)
        download.assert_called_once_with(pin["url"], pin["installer_sha256"], self.work / "cache")
        manifest = verify_artifacts(graph, release, check_session=False)
        seed_session(release, manifest)
        (settings_path(release).parent / "resources/.timing-cache").touch()
        self.assertEqual(verify_artifacts(graph, release), manifest)
        installed_engine = settings_path(release).parent / "resources" / engine.name
        installed_engine.write_text("modified")
        with self.assertRaisesRegex(ConfigurationError, "session artifact.*changed"):
            verify_artifacts(graph, release)

    def test_usb_preflight_scopes_the_video_port_and_sensor_controller(self):
        self.select_zed()
        site = self.graph()["site"]
        generated = script(site)
        self.assertIn('KERNELS=="2-1.3"', generated)
        self.assertIn('ATTRS{serial}=="12345678"', generated)
        self.assertNotIn('MODE="0666"', generated)
        sysfs, dev = self.work / "sys", self.work / "dev"

        def usb(port, attributes):
            path = sysfs / "bus/usb/devices" / port
            path.mkdir(parents=True)
            for key, value in dict(idVendor="2b03", **attributes).items():
                (path / key).write_text(value)
            return path

        video = usb("2-1.3", dict(idProduct="f880", serial="OV580", speed="5000"))
        usb("2-1.4", dict(idProduct="f880", serial="OV580", speed="5000"))
        sensor = usb("1-2.3.2", dict(idProduct="f881", serial="12345678", busnum="1", devnum="2"))
        controller = dev / "bus/usb/001/002"
        controller.parent.mkdir(parents=True)
        controller.touch()

        def node(device_class, name, parent, *, provide_access_node=True):
            path = sysfs / "class" / device_class / name
            path.mkdir(parents=True)
            (path / "device").symlink_to(parent, target_is_directory=True)
            if provide_access_node:
                (dev / name).touch()

        node("video4linux", "video0", video)
        node("video4linux", "video1", video)
        args = ("12345678", "OV580", "2-1.3")
        self.assertFalse(preflight(*args, sysfs=sysfs, dev=dev))
        node("hidraw", "hidraw0", sensor, provide_access_node=False)
        self.assertTrue(preflight(*args, sysfs=sysfs, dev=dev))
        with self.assertRaisesRegex(ConfigurationError, "selected port.*found 0"):
            preflight("12345678", "OV580", "2-1.5", sysfs=sysfs, dev=dev)
        controller.unlink()
        with self.assertRaisesRegex(ConfigurationError, "read/write access"):
            preflight(*args, sysfs=sysfs, dev=dev)

    def test_native_optimization_binds_the_session_paths_and_reuses_engine(self):
        self.select_zed(tracking=True)
        self.site["hardware"]["front_camera"]["zed_onnx_models"] = ["cones"]
        self.save()
        graph = self.graph()
        release = self.work / "release"
        source = release / "model-inputs/cones.onnx"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"pinned cones")
        graph["sources"]["models"]["cones"]["onnx_sha256"] = file_digest(source)
        session = session_prefix(release)
        engine = session / "resources" / (".cones_" + md5(source.read_bytes(), usedforsecurity=False).hexdigest()
                                          + ".model2_optimized-host")
        engine.parent.mkdir(parents=True)
        cached = self.work / "offline/resources" / engine.name
        cached.parent.mkdir(parents=True)
        cached.write_bytes(b"optimized cones")
        onnx = native_model_path(release, "cones")
        calls = []

        def command(argv, *, env=None):
            calls.append(argv)
            if env:
                self.assertEqual(env["ZED_DIR"], str(session))
                self.assertEqual(argv[1], onnx)
                self.assertEqual(file_digest(onnx), file_digest(source))
                self.assertEqual(engine.read_bytes(), b"optimized cones")
                (engine.parent / ".a101602_timing_cache").touch()

        optimize_native(graph, release, command)
        self.assertEqual(len(calls), 2)
        verify_native_optimization(graph, release, "cones")
        self.assertFalse((release / "zed-native/resources/.a101602_timing_cache").exists())
        engine.unlink()
        seed_native_optimization(graph, release)
        verify_native_optimization(graph, release, "cones")
        self.assertEqual(engine.read_bytes(), b"optimized cones")
