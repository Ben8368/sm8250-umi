#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Serve the generated status page on a systemd-accepted connection."""
from http.server import BaseHTTPRequestHandler
import socket

from umi_ota_status import PAGE


# The NCM peer keeps this DHCP reservation across the fnOS OVS handoff.
USB_PEER = '172.16.42.2'


class StatusHandler(BaseHTTPRequestHandler):
    server_version = 'UmiOTA'
    sys_version = ''

    def log_message(self, _format, *_args):
        # Do not log request data to the system journal.
        pass

    def do_GET(self):
        self.respond(True)

    def do_HEAD(self):
        self.respond(False)

    def respond(self, send_body):
        if self.client_address[0] != USB_PEER:
            self.send_error(403)
            return
        if self.path not in ('/', '/umi-ota-status.html'):
            self.send_error(404)
            return
        try:
            body = PAGE.read_bytes()
        except OSError:
            self.send_error(503, 'Umi OTA status unavailable')
            return
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        if send_body:
            self.wfile.write(body)


if __name__ == '__main__':
    with socket.socket(fileno=0) as connection:
        connection.settimeout(4)
        StatusHandler(connection, connection.getpeername(), None)
