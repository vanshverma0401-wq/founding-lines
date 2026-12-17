"""No model binary: lock exercised across real processes and both timed entry points."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import live
import studio_setup
import studio_timed_lease as lease
import timed_fork_native
import timed_match


class TimedLease(unittest.TestCase):
    def test_child_can_reuse_inherited_description_and_owner_survives_parent_fd(self):
        with TemporaryDirectory() as t:
            root=Path(t)
            code=(
                'import sys;from studio_timed_lease import acquire;'
                '\nwith acquire(sys.argv[1],consume_handoff=True) as fd:'
                '\n print("child acquired",flush=True);sys.stdin.readline()'
            )
            with lease.acquire(root) as fd:
                env={**os.environ,lease.HANDOFF_ENV:str(fd)}
                child=subprocess.Popen([sys.executable,'-c',code,str(root)],pass_fds=(fd,),env=env,
                                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
                self.addCleanup(child.kill)
                self.assertEqual(child.stdout.readline().strip(),'child acquired')
            with self.assertRaisesRegex(ValueError,'already running'):
                with lease.acquire(root): pass
            child.communicate('\n',timeout=5)
            self.assertEqual(child.returncode,0)
            with lease.acquire(root): pass

    def test_changed_wrong_or_unowned_lock_file_fails_closed(self):
        with TemporaryDirectory() as t:
            root=Path(t)
            with open(root/'different','wb') as wrong:
                (root/lease.LOCK_NAME).touch(mode=0o600)
                dup=os.dup(wrong.fileno())
                with patch.dict(os.environ,{lease.HANDOFF_ENV:str(dup)}),self.assertRaisesRegex(ValueError,'exact owner-only'):
                    with lease.acquire(root,consume_handoff=True): pass
            (root/lease.LOCK_NAME).unlink()
            (root/lease.LOCK_NAME).symlink_to(root/'different')
            with self.assertRaises(OSError):
                with lease.acquire(root): pass

    def test_both_standalone_entries_fail_before_server_when_project_is_busy(self):
        with TemporaryDirectory() as t:
            project=Path(t)
            root=project/'sibling-worktree';root.mkdir()
            folder=project/'private';folder.mkdir(mode=0o700)
            scenario=Path(timed_match.ROOT)/'scenario-full-scope-candidate.json'
            # The configured native machine gets past the host check, so the busy lease is what stops both entries.
            with lease.acquire(project),patch.object(timed_match,'ROOT',root), \
                    patch.dict(os.environ,{'FOUNDING_LINES_STUDIO_HOST':'operator-studio.local'}), \
                    patch('socket.gethostname',return_value='operator-studio.local'), \
                    patch.object(timed_match,'source_pins',return_value={}),patch.object(live,'pins',return_value={}), \
                    patch.object(live,'server') as server:
                with self.assertRaisesRegex(ValueError,'already running'):
                    timed_fork_native.start(folder)
                with self.assertRaises(SystemExit) as error:
                    timed_match.main(['--scenario',str(scenario),'--folder',str(folder),'--smoke-seconds','30'])
                self.assertEqual(error.exception.code,2)
                server.assert_not_called()
            with lease.acquire(project): pass

    def test_browser_releases_after_process_spawn_error(self):
        with TemporaryDirectory() as t:
            project=Path(t)
            root=project/'sibling-worktree';root.mkdir()
            folder=project/'private';folder.mkdir(mode=0o700)
            launcher=studio_setup.LocalLauncher(project/'presets')
            with patch.object(studio_setup,'ROOT',root),patch.object(studio_setup.subprocess,'Popen',side_effect=OSError('test')):
                with self.assertRaises(OSError):
                    launcher.start_process(['none'],folder,'timed-fork','failure.log')
            self.assertIsNone(launcher.proc)
            with lease.acquire(project): pass
