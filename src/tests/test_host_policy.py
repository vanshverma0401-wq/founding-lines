"""Portable defaults and explicit strict-host execution, without model inference."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import studio_fork_panel
import studio_setup
import timed_fork_native
import live

ENV = 'FOUNDING_LINES_REQUIRE_STUDIO_HOST'


class PreflightReached(Exception):
    pass


class HostPolicy(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        os.environ.pop(ENV, None)
        self.hostname = patch('socket.gethostname', return_value='research-laptop.local')
        self.hostname.start()
        self.addCleanup(self.hostname.stop)

    def assert_portable(self, guard):
        try:
            guard()
        except ValueError as error:
            self.fail('Default host policy rejected a portable call: ' + str(error))

    def test_default_panel_guard_allows_another_hostname(self):
        self.assert_portable(studio_fork_panel.require_studio)

    def test_default_native_guard_allows_another_hostname(self):
        self.assert_portable(timed_fork_native._studio)

    def test_explicit_zero_keeps_portable_default(self):
        os.environ[ENV] = '0'
        self.assert_portable(studio_fork_panel.require_studio)
        self.assert_portable(timed_fork_native._studio)

    def test_strict_panel_guard_rejects_another_hostname(self):
        os.environ[ENV] = '1'
        with self.assertRaisesRegex(ValueError, 'Mac Studio'):
            studio_fork_panel.require_studio()

    def test_strict_native_guard_rejects_another_hostname(self):
        os.environ[ENV] = '1'
        with self.assertRaisesRegex(ValueError, 'Mac Studio'):
            timed_fork_native._studio()

    def test_strict_mode_allows_the_named_studio(self):
        os.environ[ENV] = '1'
        with patch('socket.gethostname', return_value='Mac-Studio.local'):
            studio_fork_panel.require_studio()
            timed_fork_native._studio()

    def test_default_launcher_reaches_preflight_on_another_hostname(self):
        with TemporaryDirectory() as folder:
            launcher = studio_setup.LocalLauncher(Path(folder) / 'runs')
            with patch('studio_setup.match_setup.preflight', side_effect=PreflightReached) as preflight:
                try:
                    launcher.launch({})
                except PreflightReached:
                    pass
                except ValueError as error:
                    self.fail('Default launcher was blocked before preflight: ' + str(error))
                else:
                    self.fail('Launcher did not reach preflight')
                preflight.assert_called_once()

    def test_strict_launcher_blocks_before_preflight(self):
        os.environ[ENV] = '1'
        with TemporaryDirectory() as folder:
            launcher = studio_setup.LocalLauncher(Path(folder) / 'runs')
            with patch('studio_setup.match_setup.preflight') as preflight:
                with self.assertRaisesRegex(ValueError, 'Mac Studio'):
                    launcher.launch({})
                preflight.assert_not_called()

    def test_runtime_pin_records_actual_machine_on_a_portable_host(self):
        with patch('live.subprocess.check_output', return_value='test-runtime\n'):
            pin = live.pins(live.ROOT / 'scenario.json', 1, assignments={})
        self.assertEqual(pin['machine'], 'research-laptop.local')
