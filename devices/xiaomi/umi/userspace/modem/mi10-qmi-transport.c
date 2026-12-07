// SPDX-License-Identifier: GPL-2.0
/* QRTR discovery, QMI request/reply transport and TLV codec for mi10-qmi. */
#define _GNU_SOURCE
#include <errno.h>
#include <linux/qrtr.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include "mi10-qmi-transport.h"

#ifndef AF_QIPCRTR
#define AF_QIPCRTR 42
#endif

int qmi_sock = -1;
static struct sockaddr_qrtr ns_sq;
int qmi_timeout_ms = 5000;
static uint16_t txn;
unsigned int qmi_last_error;
int qmi_last_len;			/* TLV bytes in the last reply, also on errors */
volatile sig_atomic_t qmi_stopping;

static int now_ms(void)
{
	struct timespec ts;

	clock_gettime(CLOCK_MONOTONIC, &ts);
	return ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

int open_sock(void)
{
	socklen_t sl = sizeof(ns_sq);

	qmi_sock = socket(AF_QIPCRTR, SOCK_DGRAM, 0);
	if (qmi_sock < 0 || getsockname(qmi_sock, (struct sockaddr *)&ns_sq, &sl) < 0) {
		fprintf(stderr, "qrtr socket: %s\n", strerror(errno));
		return -1;
	}
	ns_sq.sq_port = QRTR_PORT_CTRL;
	txn = getpid() & 0x7fff;
	return 0;
}

/* receive one datagram before the deadline */
static ssize_t recv_until(void *buf, size_t len, struct sockaddr_qrtr *from, int deadline)
{
	for (;;) {
		struct pollfd p = { .fd = qmi_sock, .events = POLLIN };
		socklen_t sl = sizeof(*from);
		int left = deadline - now_ms();
		ssize_t n;

		if (left <= 0 || qmi_stopping) {
			errno = qmi_stopping ? EINTR : ETIMEDOUT;
			return -1;
		}
		if (poll(&p, 1, left) <= 0)
			continue;
		n = recvfrom(qmi_sock, buf, len, 0, (struct sockaddr *)from, &sl);
		if (n >= 0 || errno != EINTR)
			return n;
	}
}

/* Servers for SERVICE (0: all) as the name service lists them. */
int lookup(unsigned int service, struct svc *out, int max)
{
	struct ctrl_pkt pkt = { .cmd = QRTR_NEW_LOOKUP, .service = service };
	int deadline = now_ms() + qmi_timeout_ms, n = 0;

	if (sendto(qmi_sock, &pkt, sizeof(pkt), 0, (struct sockaddr *)&ns_sq, sizeof(ns_sq)) < 0) {
		fprintf(stderr, "lookup: %s\n", strerror(errno));
		return -1;
	}
	for (;;) {
		struct sockaddr_qrtr from;
		struct ctrl_pkt r;
		ssize_t len = recv_until(&r, sizeof(r), &from, deadline);

		if (len < 0)
			break;
		if (from.sq_port != QRTR_PORT_CTRL || len < (ssize_t)sizeof(r) || r.cmd != QRTR_NEW_SERVER)
			continue;
		if (!r.service && !r.instance && !r.node && !r.port)
			break;		/* end of the list */
		if (n < max)
			out[n++] = (struct svc){ r.service, r.instance & 0xff, r.instance >> 8, r.node, r.port };
	}
	return n;
}

int find_service(unsigned int service, struct svc *s)
{
	struct svc list[8];
	int n = lookup(service, list, 8);

	if (n <= 0)
		return -1;
	*s = list[0];
	return 0;
}

/*
 * One QMI request. Returns the length of the reply's TLV area in resp, -1
 * on transport failure or timeout, -2 if the modem answered with an error
 * (code in qmi_last_error).
 */
int qmi_req(const struct svc *s, uint16_t msg, const uint8_t *tlv, size_t tlen,
		   uint8_t *resp, size_t rmax)
{
	struct sockaddr_qrtr to = { .sq_family = AF_QIPCRTR, .sq_node = s->node, .sq_port = s->port };
	uint8_t req[1024], buf[8192];
	int deadline = now_ms() + qmi_timeout_ms;
	uint16_t id = ++txn;

	if (tlen + 7 > sizeof(req))
		return -1;
	req[0] = 0;			/* request */
	req[1] = id;
	req[2] = id >> 8;
	req[3] = msg;
	req[4] = msg >> 8;
	req[5] = tlen;
	req[6] = tlen >> 8;
	memcpy(req + 7, tlv, tlen);
	if (sendto(qmi_sock, req, tlen + 7, 0, (struct sockaddr *)&to, sizeof(to)) < 0)
		return -1;
	for (;;) {
		struct sockaddr_qrtr from;
		ssize_t n = recv_until(buf, sizeof(buf), &from, deadline);
		size_t len;

		if (n < 0)
			return -1;
		if (from.sq_node != s->node || from.sq_port != s->port || n < 7)
			continue;
		if (buf[0] != 2 || (buf[1] | buf[2] << 8) != id || (buf[3] | buf[4] << 8) != msg)
			continue;	/* indication, or another transaction */
		len = buf[5] | buf[6] << 8;
		if (len > (size_t)n - 7)
			len = n - 7;
		if (len > rmax)
			len = rmax;
		memcpy(resp, buf + 7, len);
		qmi_last_len = len;
		for (size_t o = 0; o + 3 <= len;) {
			unsigned int t = resp[o], l = resp[o + 1] | resp[o + 2] << 8;

			if (t == 0x02 && l >= 4 && o + 3 + l <= len && (resp[o + 3] | resp[o + 4] << 8)) {
				qmi_last_error = resp[o + 5] | resp[o + 6] << 8;
				return -2;
			}
			o += 3 + l;
		}
		return len;
	}
}

const uint8_t *tlv_get(const uint8_t *b, int len, unsigned int type, unsigned int *tl)
{
	for (int o = 0; o + 3 <= len;) {
		unsigned int t = b[o], l = b[o + 1] | b[o + 2] << 8;

		if (o + 3 + (int)l > len)
			return NULL;
		if (t == type) {
			*tl = l;
			return b + o + 3;
		}
		o += 3 + l;
	}
	return NULL;
}

size_t put_tlv(uint8_t *b, size_t o, unsigned int t, const void *v, size_t l)
{
	b[o] = t;
	b[o + 1] = l;
	b[o + 2] = l >> 8;
	memcpy(b + o + 3, v, l);
	return o + 3 + l;
}
