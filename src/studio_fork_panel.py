"""Studio-only browser control of private, pinned 60–180s local timed forks."""
from host_policy import studio_host_allowed
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import re
import socket
import sys
import uuid
import zipfile

import engine
from match_clock import S, Schedule
import replay_archive
import timed_fork_native as native
import timed_fork_runner as forkio
import timed_match

RUN_ID = re.compile(r'fork-[0-9a-f]{32}')
PRIVATE_FILES = (forkio.PARENT_FILE,forkio.FORK_FILE,native.PIN,native.SCENARIO,'replay.json','clock-receipt.json')


def require_studio():
    if not studio_host_allowed():
        raise ValueError('The local timed child panel runs only on Mac Studio')


class StudioForkPanel:
    def __init__(self, root, launcher, source):
        self.root=Path(root); self.launcher=launcher; self.source=Path(source)

    def folder(self, run):
        if type(run) is not str or not RUN_ID.fullmatch(run):
            raise ValueError('Use a valid Studio fork run ID')
        folder=self.root/run
        forkio._private_folder(self.root)
        forkio._private_folder(folder)
        return folder

    def prepare(self,parent,metadata):
        require_studio()
        if type(metadata) is not dict or set(metadata)!={'turn','future','seconds','cadence'} or any(
                type(metadata[k]) is not int for k in ('turn','seconds','cadence')):
            raise ValueError('Specify exact fork turn, future patch, and whole clock seconds')
        duration=metadata['seconds'];cadence=metadata['cadence']
        if not 60<=duration<=180 or not 10<=cadence<=duration or duration//cadence not in (1,2,3):
            raise ValueError('Use 60–180 seconds with one to three short local windows')
        if not isinstance(parent,bytes) or not 0<len(parent)<=forkio.MAX_PARENT_BYTES:
            raise ValueError('Exact replay file is missing or too large')
        with self.launcher.lock:
            self.launcher.assert_idle()
            self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
            forkio._private_folder(self.root)
            destination=self.root/('fork-'+uuid.uuid4().hex)
            with TemporaryDirectory(prefix='.exact-fork-upload-',dir=self.root) as t:
                p=Path(t)/forkio.PARENT_FILE
                draft=Path(t)/'prepared'
                forkio._copy_bytes_exclusive(p,parent)
                native.prepare(draft,p,metadata['turn'],metadata['future'],Schedule(duration*S,cadence*S,5*S))
                draft.rename(destination)  # only a fully pinned receipt is addressable by the browser
            requested=self.status(destination.name)
            if not requested['can_start']:
                raise ValueError('Fork preparation produced no launchable pin')
            return requested

    def status(self,run):
        require_studio()
        folder=self.folder(run)
        guards=(folder/forkio.FORK_FILE,folder/native.PIN,folder/native.SCENARIO,folder/forkio.PARENT_FILE)
        if any(p.is_symlink() or not p.is_file() for p in guards):
            raise ValueError('Private fork preparation is incomplete')
        manifest=timed_match.read(guards[0]); pin=timed_match.read(guards[1])
        challenge=engine.digest(manifest)
        if pin['ancestry_sha256']!=challenge:
            raise ValueError('Fork ancestry and preparation pin differ')
        journal=folder/'journal.json'
        if journal.is_symlink():raise ValueError('Fork journal cannot be a link')
        running=(self.launcher.kind=='timed-fork' and self.launcher.folder==folder
                 and self.launcher.proc is not None and self.launcher.proc.poll() is None)
        exit_code=(self.launcher.proc.poll() if self.launcher.kind=='timed-fork'
                   and self.launcher.folder==folder and self.launcher.proc is not None else None)
        j=timed_match.read(journal) if journal.is_file() else None
        if j and (j['guard'].get('source')!=pin or j['guard'].get('fork_ancestry_sha256')!=challenge):
            raise ValueError('Fork journal does not match this private preparation')
        sealed=bool(j and j['status'] in ('ended','terminal'))
        archivable=sealed and all((folder/k).is_file() and not (folder/k).is_symlink() for k in PRIVATE_FILES)
        return {'kind':'short-local-timed-fork','run':run,'challenge':challenge,
                'inherited_rounds':manifest['inherited_rounds'],'parent_replay_sha256':manifest['parent_replay_sha256'],
                'parent_checkpoint_sha256':manifest['parent_checkpoint_sha256'],'era':pin['era'],
                'source_changes_count':len(pin['source_changes']),
                'duration_seconds':manifest['child_schedule']['duration_ns']//S,
                'cadence_seconds':manifest['child_schedule']['cadence_ns']//S,
                'models':{s:a['name'] for s,a in pin['local']['assignments'].items()},
                'status':'running' if running else 'sealed' if sealed else 'interrupted' if j else 'start failed' if exit_code else 'prepared',
                'new_committed_rounds':sum(w['status']=='committed' for w in j['windows']) if j else 0,
                'can_start':not running and not j,'can_resume':bool(j and not running and not sealed),
                'can_download':bool(archivable and not running)}

    def launch(self,data,*,resume=False):
        require_studio()
        if type(data) is not dict or set(data)!={'run','challenge','confirmed'} or data['confirmed'] is not True:
            raise ValueError('Confirm this exact private short local fork before launching')
        with self.launcher.lock:
            self.launcher.assert_idle()
            f=self.folder(data['run'])
            current=self.status(data['run'])
            if data['challenge']!=current['challenge'] or not current['can_resume' if resume else 'can_start']:
                raise ValueError('Fork preparation or current start/resume state changed')
            # Revalidate/archive and code pins before process launch. Native start
            # repeats this verification in the child before opening any model server.
            c=forkio.open_context(f)
            if timed_match.read(f/native.PIN)!=native._collect(c,f/native.SCENARIO):
                raise ValueError('Installed snapshot, source or scenario changed after preflight')
            command=[sys.executable,str(self.source/'timed_fork_native.py'),'start',str(f)]
            if resume:command.append('--resume')
            self.launcher.start_process(command,f,'timed-fork',f'panel-start-{uuid.uuid4().hex}.log')
            return self.status(data['run'])

    def artifact(self, data):
        require_studio()
        if (type(data) is not dict or set(data)!={'run','challenge','confirmed','classification'}
                or data['confirmed'] is not True or data['classification'] not in ('private-exact','public-map-only')):
            raise ValueError('Choose and confirm an explicit replay classification')
        status=self.status(data['run'])
        if data['challenge']!=status['challenge'] or not status['can_download']:
            raise ValueError('A sealed child replay is required')
        folder=self.folder(data['run'])
        replay=native.verify(folder)
        if data['classification']=='public-map-only':
            spec,turns=replay_archive.public_projection(replay)
            return replay_archive.encode({**spec,'turns':turns}),'application/json','founding-lines-fork-map-only.json'
        # Private verification needs both original files; never include runtime
        # logs/journal or extra paths. All members have fixed audited filenames.
        buffer=io.BytesIO()
        with zipfile.ZipFile(buffer,'w',compression=zipfile.ZIP_DEFLATED) as bundle:
            for name in PRIVATE_FILES:
                path=folder/name
                if path.is_symlink() or not path.is_file():
                    raise ValueError('A private artifact unexpectedly changed')
                bundle.write(path,name)
        return buffer.getvalue(),'application/zip','founding-lines-fork-PRIVATE-exact.zip'
