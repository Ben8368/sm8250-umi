#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Publish a small status page for the fnOS WebUI."""
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import platform
import tempfile

import umi_trial as trial


PAGE = Path('/var/lib/umi-ota/status.html')
STATES = {
    'idle': 'No kernel trial recorded',
    'queued': 'Kernel queued for the next reboot',
    'armed': 'Kernel ready to try once',
    'checking': 'Checking the trial kernel',
    'staging-failed': 'Kernel preparation failed. The stable boot slot was retained.',
    'enrollment-failed': 'Kernel trials could not be enabled. Check the enrollment log.',
    'confirmation-failed': 'Kernel health confirmation failed',
    'rolled-back': 'Kernel trial rolled back',
    'confirmed': 'Kernel trial confirmed',
    'cancelled': 'Kernel update cancelled',
}
REQUEST_DIAGNOSTICS = {'request-missing', 'request-page-unavailable'}
SLOT_DIAGNOSTICS = {'slot-rejected', 'payload-rejected', 'watchdog-rejected',
                    'handoff-started', 'efi-returned'}
MANIFEST_SIZE = 8 + 36 + 3 * (4 + 32) + 32


def manifest_digest(manifest):
    """Identify the manifest even if the referenced payload was damaged."""
    if (len(manifest) == MANIFEST_SIZE and manifest.startswith(b'UMISLOT1')
            and sha256(manifest[:-32]).digest() == manifest[-32:]):
        return manifest[-32:].hex()
    return None


def boot_diagnostic(cmdline, manifest):
    values = [arg.partition('=')[2] for arg in cmdline.split()
              if arg.startswith('umi.bootdiag=')]
    if len(values) != 1:
        return None
    phase, dot, digest = values[0].partition('.')
    if phase in REQUEST_DIAGNOSTICS and not dot:
        return phase
    if phase in SLOT_DIAGNOSTICS and dot and len(manifest) == MANIFEST_SIZE:
        if digest == manifest[-32:].hex():
            return phase
    return None


def rollback_diagnostic(directory, cmdline=Path('/proc/cmdline')):
    try:
        with (directory / 'rolled-back.bin').open('rb') as record:
            return boot_diagnostic(cmdline.read_text(), record.read(MANIFEST_SIZE + 1))
    except OSError as error:
        print(f'could not read rollback diagnostic: {error}', flush=True)
        return None


def read(directory):
    path = directory / 'ota-status.json'
    status = json.loads(path.read_text()) if path.is_file() else {'state': 'idle'}
    return {**status, 'running_kernel': platform.release()}


def refresh(directory, report_path):
    """Reconcile a power loss between the durable slot change and the status write."""
    try:
        report = json.loads(report_path.read_text()) if report_path.is_file() else {}
        slot = Path(report.get('slot', '')).name
        current = read(directory)
        if (slot and not (directory / 'requested').exists()
                and current['state'] not in ('cancelled', 'enrollment-failed')):
            matches = {}
            for state in ('confirmed', 'rolled-back'):
                path = directory / (state + '.bin')
                if not path.is_file():
                    continue
                if manifest_digest(path.read_bytes()) == slot:
                    matches[state] = path.stat().st_mtime_ns
                elif (current['state'] == state
                      and path.stat().st_ctime_ns >= report_path.stat().st_mtime_ns):
                    # This attempt was retired before it could replace trial.json.
                    return publish(directory)
            if current['state'] in matches and current.get('candidate') == report['release']:
                # Retrying identical bytes can leave two matching records.
                return publish(directory)
            if matches:
                # A later stable boot cannot explain a historical rollback.
                state = max(matches, key=lambda name: (matches[name], name == 'rolled-back'))
                publish(directory, state, report['release'])
                return
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f'could not reconcile OTA status: {error}', flush=True)
    publish(directory)


def show(status, page):
    # Expose status only, with no logs, storage details, digests, configuration
    # or package transaction output. The status reader is unprivileged.
    page.parent.mkdir(mode=0o755, parents=True, exist_ok=True)
    message = STATES.get(status['state'], 'Unknown kernel trial state')
    running = escape(status['running_kernel'])
    candidate = escape(status.get('candidate') or '—')
    page_text = (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="refresh" content="15">'
        '<title>Umi kernel update</title><h1>Umi kernel update</h1>'
        f'<p>{message}</p><dl><dt>Running kernel</dt><dd>{running}</dd>'
        f'<dt>Candidate kernel</dt><dd>{candidate}</dd></dl>'
    )
    with tempfile.NamedTemporaryFile(dir=page.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(page_text.encode())
            file.flush()
            temporary.chmod(0o644)
            os.replace(temporary, page)
        finally:
            temporary.unlink(missing_ok=True)


def publish(directory, state=None, release=None, *, diagnostic=None, page=PAGE):
    try:
        if state is None:
            status = read(directory)
        else:
            status = {'state': state, 'candidate': release, 'running_kernel': platform.release()}
            if state == 'rolled-back' and diagnostic:
                status['boot_diagnostic'] = diagnostic
                print(f'U-Boot trial diagnostic: {diagnostic}', flush=True)
            trial.SLOTS['replace'](directory / 'ota-status.json', json.dumps(status).encode())
            print(STATES[state], flush=True)
        show(status, page)
    except (OSError, ValueError) as error:
        print(f'could not publish OTA status: {error}', flush=True)
