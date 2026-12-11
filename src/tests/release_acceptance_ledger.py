"""Detached release gate: validate every row and referenced evidence bytes.

This is deliberately not a substitute for a human reviewing what each
artifact actually proves. An open row is valid for a checkpoint, not release.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

REQUIREMENTS = {f'P{i:02}' for i in range(1, 16)} | {f'A{i:02}' for i in range(1, 13)}
EVIDENCE = {'affordance', 'successful_resolution', 'negative', 'interruption',
            'persistence', 'viewer', 'revision', 'resume_command'}
ARTIFACTS = EVIDENCE - {'revision', 'resume_command'}


def examine(document, root):
    if document['schema'] not in {'fl.release-prep.v1', 'fl.release-ledger.v1'}:
        raise ValueError('Unsupported ledger schema')
    ids, closed, pending = set(), [], {}
    file_hashes = {}
    for row in document['requirements']:
        key = row['id']
        if key in ids or key not in REQUIREMENTS:
            raise ValueError(f'Unknown or duplicate requirement: {key}')
        ids.add(key)
        marks = row['closure_evidence']
        if row['status'] not in {'open', 'closed'} or marks.keys() != EVIDENCE:
            raise ValueError(f'{key}: invalid row status or missing evidence fields')
        missing = sorted(name for name, item in marks.items() if item is None)
        if row['status'] == 'closed':
            if missing:
                raise ValueError(f'{key}: closed but lacks {missing}')
            closed.append(key)
        else:
            pending[key] = {'missing': missing, 'latest_acceptance': row['latest_acceptance']}
        for name in ARTIFACTS:
            evidence = marks[name]
            if evidence is None:
                continue
            if not isinstance(evidence, dict) or not all(evidence.get(k) for k in ('path', 'sha256', 'finding')):
                raise ValueError(f'{key}/{name}: evidence needs artifact path, SHA-256, and finding')
            path = (root / evidence['path']).resolve()
            if root not in path.parents or not path.is_file():
                raise ValueError(f'{key}/{name}: missing or outside artifact root')
            if path not in file_hashes:
                file_hashes[path] = hashlib.sha256(path.read_bytes()).hexdigest()
            if file_hashes[path] != evidence['sha256']:
                raise ValueError(f'{key}/{name}: artifact digest mismatch')
        revision, command = marks['revision'], marks['resume_command']
        if revision is not None and not re.fullmatch('[a-f0-9]{40}', revision):
            raise ValueError(f'{key}: revision must pin the 40-hex commit')
        if command is not None and (not isinstance(command, str) or not command.strip()):
            raise ValueError(f'{key}: invalid resume command')
    if ids != REQUIREMENTS:
        raise ValueError(f'Ignored requirements: {sorted(REQUIREMENTS - ids)}')
    return {'covered_rows': len(ids), 'closed_rows': sorted(closed),
            'open_rows': pending, 'verified_artifacts': len(file_hashes)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ledger', type=Path)
    parser.add_argument('--artifact-root', type=Path, default=Path.cwd())
    parser.add_argument('--release', action='store_true')
    args = parser.parse_args()
    summary = examine(json.loads(args.ledger.read_text()), args.artifact_root.resolve())
    print(json.dumps(summary, indent=2))
    if args.release and summary['open_rows']:
        raise SystemExit('Not a release: pending requirements remain')
