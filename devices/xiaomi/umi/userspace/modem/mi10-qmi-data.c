// SPDX-License-Identifier: GPL-2.0
/* Bring up and monitor the modem data session. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/qrtr.h>
#include <poll.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <syslog.h>
#include <unistd.h>

#include "mi10-qmi-data.h"
#include "mi10-qmi-transport.h"

static int kmsg_fd = -1;

static void on_term(int sig)
{
	(void)sig;
	qmi_stopping = 1;
}

/* to stderr and syslog; with to_kmsg also to the kernel log (screen, pstore) */
static void say(int to_kmsg, const char *fmt, ...)
{
	char line[400];
	va_list ap;

	va_start(ap, fmt);
	vsnprintf(line, sizeof(line), fmt, ap);
	va_end(ap);
	fprintf(stderr, "%s\n", line);
	syslog(LOG_INFO, "%s", line);
	if (to_kmsg && kmsg_fd >= 0)
		dprintf(kmsg_fd, "mi10: modem: data: %s\n", line);
}

static size_t put_u32(uint8_t *b, size_t o, unsigned int t, uint32_t v)
{
	uint8_t le[4] = { v, v >> 8, v >> 16, v >> 24 };

	return put_tlv(b, o, t, le, 4);
}

static size_t put_ep(uint8_t *b, size_t o, unsigned int t, uint32_t iface)
{
	/* endpoint: QMI_DATA_ENDPOINT_TYPE_PCIE (3), interface number */
	uint8_t ep[8] = { 3, 0, 0, 0, iface, iface >> 8, iface >> 16, iface >> 24 };

	return put_tlv(b, o, t, ep, 8);
}

static uint32_t get_u32(const uint8_t *b, int len, unsigned int t, int *ok)
{
	unsigned int l;
	const uint8_t *v = tlv_get(b, len, t, &l);

	*ok = v && l >= 4;
	return *ok ? (uint32_t)(v[0] | v[1] << 8 | v[2] << 16 | (uint32_t)v[3] << 24) : 0;
}

static void ip4(char *out, uint32_t a)
{
	sprintf(out, "%u.%u.%u.%u", a >> 24, (a >> 16) & 255, (a >> 8) & 255, a & 255);
}

static int prefix_len(uint32_t mask)
{
	int n = 0;

	while (mask & 0x80000000u) {
		n++;
		mask <<= 1;
	}
	return n;
}

/* why a call failed or ended: TLV 0x10 (reason), 0x11 (verbose type, reason) */
static void end_reason(char *out, size_t sz, const uint8_t *b, int len)
{
	unsigned int l;
	const uint8_t *v = tlv_get(b, len, 0x10, &l), *w = tlv_get(b, len, 0x11, &l);

	snprintf(out, sz, "call end reason %d, verbose %d/%d",
		 v ? (int)(v[0] | v[1] << 8) : -1,
		 w ? (int)(w[0] | w[1] << 8) : -1, w ? (int16_t)(w[2] | w[3] << 8) : -1);
}

static int run_hook(const char *hook, char env[][64], int n)
{
	pid_t pid;
	int st;

	if (!hook)
		return 0;
	pid = fork();
	if (pid == 0) {
		for (int i = 0; i < n; i++)
			putenv(env[i]);
		execl("/bin/sh", "sh", "-c", hook, (char *)NULL);
		_exit(127);
	}
	if (pid < 0 || waitpid(pid, &st, 0) < 0)
		return -1;
	return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}

int cmd_connect(int argc, char **argv)
{
	const char *apn = NULL, *user = NULL, *pass = NULL, *hook = NULL;
	unsigned int iface = 4, mux = 1, auth = 0;
	struct svc wds, wda, dpm, dms;
	uint8_t req[512], r[4096];
	struct sigaction sa = { .sa_handler = on_term };
	char env[8][64], why[96], a[16], m[16], g[16], d1[16], d2[16];
	uint32_t handle = 0, ip, mask, gw, dns1, dns2, mtu;
	int n, ok, have_dns1, have_dns2, have_mtu, have_gw, opt, saved = qmi_timeout_ms;
	size_t o;

	optind = 1;
	while ((opt = getopt(argc, argv, "a:u:p:A:e:m:H:")) != -1) {
		switch (opt) {
		case 'a': apn = optarg; break;
		case 'u': user = optarg; break;
		case 'p': pass = optarg; break;
		case 'A': auth = !strcmp(optarg, "pap") ? 1 : !strcmp(optarg, "chap") ? 2 : 3; break;
		case 'e': iface = strtoul(optarg, NULL, 0); break;
		case 'm': mux = strtoul(optarg, NULL, 0); break;
		case 'H': hook = optarg; break;
		default: return usage();
		}
	}
	openlog("mi10-cellular", 0, LOG_DAEMON);
	kmsg_fd = open("/dev/kmsg", O_WRONLY | O_CLOEXEC);
	sigaction(SIGTERM, &sa, NULL);
	sigaction(SIGINT, &sa, NULL);

	if (find_service(SVC_WDS, &wds) || find_service(SVC_WDA, &wda)) {
		say(0, "the modem's data services are not registered");
		return 1;
	}

	/* operating mode online (the default after boot is low power) */
	if (!find_service(SVC_DMS, &dms)) {
		o = put_tlv(req, 0, 0x01, "\0", 1);
		qmi_req(&dms, 0x002E, req, o, r, sizeof(r));
	}

	/*
	 * Data port: the IP_HW0 MHI channels (100 up, 101 down) behind PCIe
	 * endpoint IFACE. The modem may already have it open; errors only logged.
	 */
	if (!find_service(SVC_DPM, &dpm)) {
		uint8_t port[17] = { 1, 3, 0, 0, 0, iface, 0, 0, 0, 101, 0, 0, 0, 100, 0, 0, 0 };

		o = put_tlv(req, 0, 0x11, port, sizeof(port));
		n = qmi_req(&dpm, 0x0020, req, o, r, sizeof(r));
		say(0, "DPM open port: %s", n >= 0 ? "ok" : n == -2 ? "qmi error" : strerror(errno));
	}

	/* raw IP inside QMAP both ways; the kernel's rmnet does the muxing */
	o = put_u32(req, 0, 0x11, 2);		/* link layer: raw IP */
	o = put_u32(req, o, 0x12, 5);		/* uplink: QMAP */
	o = put_u32(req, o, 0x13, 5);		/* downlink: QMAP */
	o = put_u32(req, o, 0x15, 32);		/* downlink: up to 32 packets... */
	o = put_u32(req, o, 0x16, 31744);	/* ...in 31 KiB (MHI MRU 32 KiB) */
	o = put_ep(req, o, 0x17, iface);
	n = qmi_req(&wda, 0x0020, req, o, r, sizeof(r));
	if (n < 0) {
		say(1, "setting the data format FAILED (%s %u)",
		    n == -2 ? "qmi error" : strerror(errno), n == -2 ? qmi_last_error : 0);
		return 1;
	}

	o = put_ep(req, 0, 0x10, iface);
	o = put_tlv(req, o, 0x11, (uint8_t[]){ mux }, 1);
	n = qmi_req(&wds, 0x00A2, req, o, r, sizeof(r));
	if (n < 0) {
		say(1, "binding mux %u FAILED (%s %u)", mux,
		    n == -2 ? "qmi error" : strerror(errno), n == -2 ? qmi_last_error : 0);
		return 1;
	}

	o = 0;
	if (apn && *apn)
		o = put_tlv(req, o, 0x14, apn, strlen(apn));
	if (user && *user) {
		o = put_tlv(req, o, 0x16, (uint8_t[]){ auth ? auth : 3 }, 1);
		o = put_tlv(req, o, 0x17, user, strlen(user));
		if (pass)
			o = put_tlv(req, o, 0x18, pass, strlen(pass));
	}
	o = put_tlv(req, o, 0x19, (uint8_t[]){ 4 }, 1);	/* IPv4 */
	say(1, "connecting (APN '%s')", apn && *apn ? apn : "network default");
	qmi_timeout_ms = 120000;	/* the network can take a while */
	n = qmi_req(&wds, 0x0020, req, o, r, sizeof(r));
	qmi_timeout_ms = saved;
	if (n < 0) {
		if (n == -2)
			end_reason(why, sizeof(why), r, qmi_last_len);
		say(1, "connecting FAILED: %s %u%s%s", n == -2 ? "qmi error" : strerror(errno),
		    n == -2 ? qmi_last_error : 0, n == -2 ? ", " : "", n == -2 ? why : "");
		return 1;
	}
	handle = get_u32(r, n, 0x01, &ok);

	/* PDP type, DNS, IP address, gateway, MTU, IP family */
	o = put_u32(req, 0, 0x10, 1u << 2 | 1u << 4 | 1u << 8 | 1u << 9 | 1u << 13 | 1u << 15);
	n = qmi_req(&wds, 0x002D, req, o, r, sizeof(r));
	if (n < 0) {
		say(1, "connected, but reading the settings FAILED");
		return 1;
	}
	ip = get_u32(r, n, 0x1E, &ok);
	if (!ok) {
		say(1, "connected, but the modem gave no IPv4 address");
		return 1;
	}
	gw = get_u32(r, n, 0x20, &have_gw);
	mask = get_u32(r, n, 0x21, &ok);
	if (!ok || !mask)
		mask = 0xffffffff;
	dns1 = get_u32(r, n, 0x15, &have_dns1);
	dns2 = get_u32(r, n, 0x16, &have_dns2);
	mtu = get_u32(r, n, 0x29, &have_mtu);
	ip4(a, ip);
	ip4(m, mask);
	ip4(g, have_gw ? gw : 0);
	ip4(d1, have_dns1 ? dns1 : 0);
	ip4(d2, have_dns2 ? dns2 : 0);
	n = 0;
	snprintf(env[n++], 64, "IP=%s", a);
	snprintf(env[n++], 64, "PREFIX=%d", prefix_len(mask));
	snprintf(env[n++], 64, "MASK=%s", m);
	snprintf(env[n++], 64, "GW=%s", have_gw ? g : "");
	snprintf(env[n++], 64, "DNS1=%s", have_dns1 && dns1 ? d1 : "");
	snprintf(env[n++], 64, "DNS2=%s", have_dns2 && dns2 ? d2 : "");
	snprintf(env[n++], 64, "MTU=%u", have_mtu && mtu ? mtu : 1500);
	say(1, "connected: %s/%d, DNS %s %s, MTU %u", a, prefix_len(mask),
	    have_dns1 ? d1 : "-", have_dns2 ? d2 : "-", have_mtu && mtu ? mtu : 1500);
	if (run_hook(hook, env, n)) {
		say(1, "the connect hook failed");
		return 1;
	}

	/*
	 * Hold the session (it ends when this socket closes) and wait, without
	 * waking up periodically: for the modem's "disconnected" indication, for
	 * the data service going away, or for SIGTERM.
	 */
	for (;;) {
		struct sockaddr_qrtr from;
		struct pollfd p = { .fd = qmi_sock, .events = POLLIN };
		socklen_t sl = sizeof(from);
		ssize_t len;

		if (qmi_stopping) {
			if (handle) {
				o = put_u32(req, 0, 0x01, handle);
				qmi_timeout_ms = 5000;
				qmi_req(&wds, 0x0021, req, o, r, sizeof(r));
			}
			say(1, "disconnected (stopped)");
			return 0;
		}
		if (poll(&p, 1, -1) <= 0)
			continue;
		len = recvfrom(qmi_sock, r, sizeof(r), 0, (struct sockaddr *)&from, &sl);
		if (len < 0)
			continue;
		if (from.sq_port == QRTR_PORT_CTRL && len >= (ssize_t)sizeof(struct ctrl_pkt)) {
			struct ctrl_pkt *c = (struct ctrl_pkt *)r;

			if ((c->cmd == QRTR_DEL_SERVER && c->node == wds.node && c->port == wds.port) ||
			    (c->cmd == QRTR_BYE && c->service == wds.node)) {
				say(1, "disconnected: the modem's data service went away");
				return 1;
			}
			continue;
		}
		if (from.sq_node != wds.node || from.sq_port != wds.port || len < 7 ||
		    r[0] != 4 || (r[3] | r[4] << 8) != 0x0022)
			continue;
		{
			int l = r[5] | r[6] << 8;
			unsigned int tl;
			const uint8_t *st = tlv_get(r + 7, l > len - 7 ? len - 7 : l, 0x01, &tl);

			if (!st || tl < 1)
				continue;
			if (st[0] == 1 || (tl >= 2 && st[1])) {
				end_reason(why, sizeof(why), r + 7, l > len - 7 ? len - 7 : l);
				say(1, "disconnected by the network (%s)", why);
				return 1;
			}
		}
	}
}
