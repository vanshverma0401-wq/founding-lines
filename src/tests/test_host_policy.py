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
HOST = 'FOUNDING_LINES_STUDIO_HOST'


class PreflightReached(Exception):
    pass


class HostPolicy(unittest.TestCase):
    def setUp(self):
        self.environment = patch.dict(os.environ)
        self.environment.start()
        self.addCleanup(self.environment.stop)
        os.environ.pop(ENV, None)
        os.environ.pop(HOST, None)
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

    def test_native_guard_explains_that_native_runs_are_outside_the_public_scope(self):
        with self.assertRaisesRegex(ValueError, 'outside the public release scope'):
            timed_fork_native._studio()

    def test_explicit_zero_keeps_portable_default(self):
        os.environ[ENV] = '0'
        self.assert_portable(studio_fork_panel.require_studio)

    def test_native_guard_allows_the_configured_machine(self):
        os.environ[HOST] = 'research-laptop.local'
        self.assert_portable(timed_fork_native._studio)

    def test_public_label_is_never_a_machine_name(self):
        os.environ[HOST] = 'reference-host.local'
        with patch('socket.gethostname', return_value='reference-host.local'):
            with self.assertRaisesRegex(ValueError, 'anonymized label'):
                timed_fork_native._studio()

    def test_strict_panel_guard_rejects_another_hostname(self):
        os.environ[ENV] = '1'
        os.environ[HOST] = 'operator-studio.local'
        with self.assertRaisesRegex(ValueError, 'Mac Studio'):
            studio_fork_panel.require_studio()

    def test_native_guard_rejects_another_hostname(self):
        os.environ[HOST] = 'operator-studio.local'
        with self.assertRaisesRegex(ValueError, 'trusted only from'):
            timed_fork_native._studio()

    def test_strict_mode_allows_the_configured_machine(self):
        os.environ[ENV] = '1'
        os.environ[HOST] = 'operator-studio.local'
        with patch('socket.gethostname', return_value='operator-studio.local'):
            studio_fork_panel.require_studio()
            timed_fork_native._studio()

    def test_strict_mode_never_pins_to_the_public_label(self):
        os.environ[ENV] = '1'
        with patch('socket.gethostname', return_value='reference-host.local'):
            with self.assertRaisesRegex(ValueError, 'Mac Studio'):
                studio_fork_panel.require_studio()

    def test_launcher_blocks_before_preflight_without_a_configured_machine(self):
        with TemporaryDirectory() as folder:
            launcher = studio_setup.LocalLauncher(Path(folder) / 'runs')
            with patch('studio_setup.match_setup.preflight') as preflight:
                with self.assertRaisesRegex(ValueError, 'outside the public release scope'):
                    launcher.launch({})
                preflight.assert_not_called()

    def test_configured_launcher_reaches_preflight(self):
        os.environ[HOST] = 'research-laptop.local'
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

    def test_mismatched_launcher_blocks_before_preflight(self):
        os.environ[HOST] = 'operator-studio.local'
        with TemporaryDirectory() as folder:
            launcher = studio_setup.LocalLauncher(Path(folder) / 'runs')
            with patch('studio_setup.match_setup.preflight') as preflight:
                with self.assertRaisesRegex(ValueError, 'trusted only from'):
                    launcher.launch({})
                preflight.assert_not_called()

    def test_runtime_pin_records_actual_machine_on_a_portable_host(self):
        with patch('live.subprocess.check_output', return_value='test-runtime\n'):
            pin = live.pins(live.ROOT / 'scenario.json', 1, assignments={})
        self.assertEqual(pin['machine'], 'research-laptop.local')
