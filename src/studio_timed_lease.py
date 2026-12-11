"""Single Mac Studio timed inference lane across panels and sibling worktrees."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import stat

HANDOFF_ENV='FOUNDING_LINES_TIMED_INFERENCE_FD'
LOCK_NAME='.founding-lines-timed-inference.lock'


def _validate(fd,path):
    opened=os.fstat(fd)
    current=os.lstat(path)
    if (not stat.S_ISREG(opened.st_mode) or opened.st_uid!=os.getuid() or opened.st_mode&0o077
            or opened.st_nlink!=1 or (opened.st_dev,opened.st_ino)!=(current.st_dev,current.st_ino)):
        raise ValueError('Studio timed inference lease is not the exact owner-only project lock')


@contextmanager
def acquire(parent,*,consume_handoff=False):
    """A handed-off descriptor keeps the same lock, not a competing lock request."""
    root=Path(parent).resolve(strict=True)
    path=root/LOCK_NAME
    handoff=os.environ.pop(HANDOFF_ENV,None) if consume_handoff else None
    if handoff is not None:
        if not handoff.isascii() or not handoff.isdigit() or not 3<=int(handoff)<65536:
            raise ValueError('Invalid Studio timed inference lease handoff')
        fd=int(handoff)
    else:fd=os.open(path,os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        _validate(fd,path)
        os.set_inheritable(fd,False)
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError('Studio timed inference is already running; no model started') from error
        # Recheck identity after the lock; never silently use a substituted path.
        _validate(fd,path)
        yield fd
    finally:
        # Never LOCK_UN a transferred descriptor. The OS drops the lock only
        # when all copies of this open file description close.
        os.close(fd)
