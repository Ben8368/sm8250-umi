#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Publish a small status page for the fnOS WebUI."""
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


def read(directory):
    path = directory / 'ota-status.json'
    status = json.loads(path.read_text()) if path.is_file() else {'state': 'idle'}
    return {**status, 'running_kernel': platform.release()}


def refresh(directory, report_path):
    """Reconcile a power loss between the durable slot change and the status write."""
    try:
        report = json.loads(report_path.read_text()) if report_path.is_file() else {}
        slot = Path(report.get('slot', '')).name
        if slot and not (directory / 'requested').exists():
            for state in ('confirmed', 'rolled-back'):
                path = directory / (state + '.bin')
                if path.is_file() and path.read_bytes()[-32:].hex() == slot:
                    if read(directory).get('state') in ('cancelled', 'enrollment-failed'):
                        break
                    publish(directory, state, report['release'])
                    return
    except (OSError, ValueError, KeyError) as error:
        print(f'could not reconcile OTA status: {error}', flush=True)
    publish(directory)


def show(status, page):
    # The fnOS nginx worker is unprivileged. Expose status only, with no logs,
    # storage details, digests, configuration or package transaction output.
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


def publish(directory, state=None, release=None, *, page=PAGE):
    try:
        if state is None:
            status = read(directory)
        else:
            status = {'state': state, 'candidate': release, 'running_kernel': platform.release()}
            trial.SLOTS['replace'](directory / 'ota-status.json', json.dumps(status).encode())
            print(STATES[state], flush=True)
        show(status, page)
    except (OSError, ValueError) as error:
        print(f'could not publish OTA status: {error}', flush=True)
