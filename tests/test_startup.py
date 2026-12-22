import copy
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from src.adb_client import AdbClient
from src.config_loader import DEFAULT_SETTINGS
from src.reroll.state_machine import RerollStateMachine


class FakeLogger:
    def info(self, *args, **kwargs):
        pass

    def section(self, *args, **kwargs):
        pass


class StartupTimingTests(unittest.TestCase):
    def _make_machine(self):
        settings = copy.deepcopy(DEFAULT_SETTINGS)
        adb = SimpleNamespace(launch_game=Mock())
        stats = SimpleNamespace(total_rounds=0)
        logger = FakeLogger()
        machine = RerollStateMachine(
            settings=settings,
            adb=adb,
            color_analyzer=None,
            ocr=None,
            rules=None,
            stats=stats,
            logger=logger,
        )
        return machine, adb

    def test_prelaunched_game_waits_only_for_remaining_initial_time(self):
        machine, adb = self._make_machine()
        with (
            patch("src.reroll.state_machine.time.perf_counter", return_value=105.0),
            patch(
                "src.reroll.state_machine.sleep_check",
                side_effect=StopIteration,
            ) as sleep_mock,
        ):
            with self.assertRaises(StopIteration):
                machine.run_forever(initial_launch_at=100.0)

        adb.launch_game.assert_not_called()
        sleep_mock.assert_called_once_with(13.0)

    def test_normal_loop_still_launches_game_and_waits_full_time(self):
        machine, adb = self._make_machine()
        with patch(
            "src.reroll.state_machine.sleep_check",
            side_effect=StopIteration,
        ) as sleep_mock:
            with self.assertRaises(StopIteration):
                machine.run_forever()

        adb.launch_game.assert_called_once_with()
        sleep_mock.assert_called_once_with(18.0)


class AdbStartupTests(unittest.TestCase):
    def test_existing_device_skips_connect_attempts(self):
        logger = FakeLogger()
        adb = AdbClient(
            game_package="com.percent.aos.cooptd",
            game_activity="com.percent.aos.cooptd/com.unity3d.player.UnityPlayerActivity",
            logger=logger,
        )

        def run_cmd(cmd, **kwargs):
            if cmd[1] == "start-server":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            if cmd[1] == "devices":
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout="List of devices attached\n127.0.0.1:5555\tdevice\n",
                )
            if cmd[1] == "-s":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            self.fail(f"Unexpected command: {cmd}")

        with (
            patch.object(AdbClient, "find_adb_executable", return_value="HD-Adb.exe"),
            patch.object(
                AdbClient,
                "get_bluestacks_port_map",
                return_value={"127.0.0.1:5555": "BlueStacks"},
            ),
            patch.object(adb, "run_cmd", return_value="Physical size: 1440x2560"),
            patch("src.adb_client.subprocess.run", side_effect=run_cmd) as run_mock,
        ):
            self.assertTrue(adb.connect_and_select_device())

        connect_calls = [
            call for call in run_mock.call_args_list if call.args[0][1] == "connect"
        ]
        self.assertEqual(connect_calls, [])

    def test_missing_devices_tries_fallback_ports(self):
        logger = FakeLogger()
        adb = AdbClient(
            game_package="com.percent.aos.cooptd",
            game_activity="com.percent.aos.cooptd/com.unity3d.player.UnityPlayerActivity",
            logger=logger,
        )
        device_calls = 0

        def run_cmd(cmd, **kwargs):
            nonlocal device_calls
            if cmd[1] == "start-server":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            if cmd[1] == "connect":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            if cmd[1] == "devices":
                device_calls += 1
                if device_calls == 1:
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout="List of devices attached\n",
                    )
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout="List of devices attached\n127.0.0.1:5555\tdevice\n",
                )
            if cmd[1] == "-s":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            self.fail(f"Unexpected command: {cmd}")

        with (
            patch.object(AdbClient, "find_adb_executable", return_value="HD-Adb.exe"),
            patch.object(AdbClient, "get_bluestacks_port_map", return_value={}),
            patch.object(adb, "run_cmd", return_value="Physical size: 1440x2560"),
            patch("src.adb_client.subprocess.run", side_effect=run_cmd) as run_mock,
        ):
            self.assertTrue(adb.connect_and_select_device())

        connect_calls = [
            call for call in run_mock.call_args_list if call.args[0][1] == "connect"
        ]
        self.assertEqual(len(connect_calls), 7)

    def test_missing_configured_port_waits_for_second_device(self):
        logger = FakeLogger()
        adb = AdbClient(
            game_package="com.percent.aos.cooptd",
            game_activity="com.percent.aos.cooptd/com.unity3d.player.UnityPlayerActivity",
            logger=logger,
        )
        device_calls = 0

        def run_cmd(cmd, **kwargs):
            nonlocal device_calls
            if cmd[1] == "start-server":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            if cmd[1] == "connect":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            if cmd[1] == "devices":
                device_calls += 1
                if device_calls == 1:
                    return subprocess.CompletedProcess(
                        cmd,
                        0,
                        stdout="List of devices attached\n127.0.0.1:5555\tdevice\n",
                    )
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=(
                        "List of devices attached\n"
                        "127.0.0.1:5605\tdevice\n"
                        "127.0.0.1:5555\tdevice\n"
                    ),
                )
            if cmd[1] == "-s":
                return subprocess.CompletedProcess(cmd, 0, stdout="")
            self.fail(f"Unexpected command: {cmd}")

        with (
            patch.object(AdbClient, "find_adb_executable", return_value="HD-Adb.exe"),
            patch.object(
                AdbClient,
                "get_bluestacks_port_map",
                return_value={
                    "127.0.0.1:5555": "BlueStacks",
                    "127.0.0.1:5605": "BlueStacks 2",
                },
            ),
            patch.object(adb, "run_cmd", return_value="Physical size: 1440x2560"),
            patch("src.adb_client.subprocess.run", side_effect=run_cmd) as run_mock,
            patch("builtins.input", return_value="2"),
        ):
            self.assertTrue(adb.connect_and_select_device())

        self.assertEqual(adb.target_serial, "127.0.0.1:5605")
        connect_calls = [
            call for call in run_mock.call_args_list if call.args[0][1] == "connect"
        ]
        self.assertEqual(len(connect_calls), 1)
        self.assertEqual(connect_calls[0].args[0][2], "127.0.0.1:5605")


if __name__ == "__main__":
    unittest.main()
