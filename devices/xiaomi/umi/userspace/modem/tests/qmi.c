// SPDX-License-Identifier: GPL-2.0-only
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/qrtr.h>
#include <poll.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

#include "fixture.h"
#include "mi10-qmi-data.h"
#include "mi10-qmi-transport.h"

static const struct svc service = { .node = 3, .port = 25 };
static uint8_t outgoing[128], incoming[128];
static size_t rx_len;
static unsigned int tx_step;
static int clock_ms, interruptions, mismatches, scenario;
enum { REPLY, EMPTY, ERROR, TRUNCATED, DEADLINE, DATA_DOWN, DATA_STOP, DATA_ERROR };

int usage(void)
{
	return 2;
}

int __wrap_open(const char *path, int flags, ...)
{
	CHECK(!strcmp(path, "/dev/kmsg") && (flags & O_WRONLY));
	errno = EACCES;
	return -1;
}

void __wrap_openlog(const char *name, int options, int facility)
{
	(void)name;
	(void)options;
	(void)facility;
}

void __wrap_syslog(int priority, const char *fmt, ...)
{
	(void)priority;
	(void)fmt;
}

int __wrap_clock_gettime(clockid_t clock, struct timespec *ts)
{
	CHECK(clock == CLOCK_MONOTONIC);
	ts->tv_sec = clock_ms / 1000;
	ts->tv_nsec = (clock_ms % 1000) * 1000000L;
	return 0;
}

int __wrap_poll(struct pollfd *p, nfds_t n, int ms)
{
	CHECK(n == 1 && p->fd == qmi_sock && p->events == POLLIN);
	if (ms < 0 && scenario == DATA_STOP) {
		CHECK(raise(SIGTERM) == 0);
		errno = EINTR;
		return -1;
	}
	if (ms < 0) {
		const uint8_t disconnect[] = { 4, 0, 0, 0x22, 0, 4, 0, 1, 1, 0, 1 };
		CHECK(scenario == DATA_DOWN && tx_step == 4);
		memcpy(incoming, disconnect, sizeof(disconnect));
		rx_len = sizeof(disconnect);
	}
	if (rx_len)
		return 1;
	clock_ms += ms;
	return 0;
}

static void reply(const uint8_t *req, const void *payload, size_t len)
{
	memcpy(incoming, req, 7);
	incoming[0] = 2;
	incoming[5] = len;
	incoming[6] = 0;
	memcpy(incoming + 7, payload, len);
	rx_len = len + 7;
}

ssize_t __wrap_sendto(int fd, const void *buf, size_t len, int flags,
		     const struct sockaddr *addr, socklen_t addrlen)
{
	const struct sockaddr_qrtr *to = (const void *)addr;
	const uint8_t *req = buf;
	const uint8_t err[] = { 2, 4, 0, 1, 0, 42, 0 };
	const uint8_t value[] = { 0x82, 1, 0, 0x55 };
	const uint8_t handle[] = { 1, 4, 0, 0x34, 0x12, 0, 0 };
	const uint8_t settings[] = { 0x1e, 4, 0, 1, 2, 0, 192, 0x21, 4, 0, 0, 255, 255, 255 };

	CHECK(fd == qmi_sock && !flags && addrlen == sizeof(*to));
	CHECK(to->sq_family == AF_QIPCRTR && to->sq_node == service.node && to->sq_port == service.port);
	CHECK(len >= 7 && len <= sizeof(outgoing) && req[0] == 0);
	CHECK((size_t)(req[5] | req[6] << 8) + 7 == len);
	memcpy(outgoing, req, len);
	if (scenario >= DATA_DOWN) {
		const uint16_t messages[] = { 0x20, 0xa2, 0x20, 0x2d, 0x21 };
		const uint8_t *tlv = req + 7;
		unsigned int tl;
		const uint8_t *v;
		CHECK(tx_step < 5 && (req[3] | req[4] << 8) == messages[tx_step]);
		switch (tx_step++) {
		case 0:
			v = tlv_get(tlv, len - 7, 0x11, &tl);
			CHECK(v && tl == 4 && v[0] == 2);
			break;
		case 1:
			v = tlv_get(tlv, len - 7, 0x11, &tl);
			CHECK(v && tl == 1 && v[0] == 5);
			break;
		case 2:
			v = tlv_get(tlv, len - 7, 0x14, &tl);
			CHECK(v && tl == 7 && !memcmp(v, "fixture", tl));
			CHECK(qmi_timeout_ms == 120000);
			reply(req, scenario == DATA_ERROR ? err : handle, sizeof(handle));
			return len;
		case 3:
			CHECK(qmi_timeout_ms == 75);
			reply(req, settings, sizeof(settings));
			return len;
		case 4:
			CHECK(scenario == DATA_STOP && len == sizeof(handle) + 7);
			CHECK(!memcmp(tlv, handle, sizeof(handle)));
			break;
		}
		reply(req, "", 0);
	} else if (scenario == ERROR) {
		reply(req, err, sizeof(err));
	} else if (scenario == REPLY) {
		reply(req, value, sizeof(value));
	} else if (scenario == TRUNCATED) {
		const uint8_t partial[] = { 0x82, 2, 0, 0x55 };
		reply(req, partial, sizeof(partial));
		incoming[5] = sizeof(partial) + 1;
	} else if (scenario == EMPTY) {
		reply(req, "", 0);
	}
	return len;
}

ssize_t __wrap_recvfrom(int fd, void *buf, size_t len, int flags,
		       struct sockaddr *addr, socklen_t *addrlen)
{
	struct sockaddr_qrtr *from = (void *)addr;
	CHECK(fd == qmi_sock && !flags && *addrlen == sizeof(*from));
	CHECK(rx_len && rx_len <= len);
	if (interruptions) {
		interruptions--;
		errno = EINTR;
		return -1;
	}
	*from = (struct sockaddr_qrtr){ .sq_family = AF_QIPCRTR, .sq_node = service.node,
		.sq_port = service.port };
	memcpy(buf, incoming, rx_len);
	if (mismatches) {
		uint8_t *r = buf;
		if (mismatches-- == 2)
			r[1] ^= 1;
		else
			from->sq_port++;
		return rx_len;
	}
	len = rx_len;
	rx_len = 0;
	return len;
}

int __wrap_find_service(unsigned int type, struct svc *out)
{
	if (type != SVC_WDS && type != SVC_WDA)
		return -1;
	*out = service;
	out->service = type;
	return 0;
}

static void setup(int mode)
{
	scenario = mode;
	qmi_sock = 1234;
	qmi_timeout_ms = 75;
	qmi_stopping = 0;
	qmi_last_len = qmi_last_error = 0;
	rx_len = tx_step = 0;
	clock_ms = interruptions = mismatches = 0;
}

static void tlv_codec(void)
{
	uint8_t b[10];
	unsigned int len;
	const uint8_t expected[] = { 0x89, 2, 0, 'a', 'b', 2, 1, 0, 'c' };
	size_t n = put_tlv(b, put_tlv(b, 0, 0x89, "ab", 2), 2, "c", 1);

	CHECK(n == sizeof(expected) && !memcmp(b, expected, n));
	CHECK(tlv_get(b, n, 2, &len) == b + 8 && len == 1);
	CHECK(!tlv_get(b, n, 3, &len));
	CHECK(!tlv_get(b, n - 1, 2, &len) && !tlv_get(b, 0, 0x89, &len));
}

static int request(uint8_t *out)
{
	return qmi_req(&service, 0x1234, (const uint8_t *)"\x01\x01\0x", 4, out, 32);
}

static void transaction_and_errors(void)
{
	uint8_t out[32];
	setup(REPLY);
	mismatches = 2;
	interruptions = 1;
	CHECK(request(out) == 4 && !mismatches && !interruptions);
	CHECK(!memcmp(outgoing + 3, "\x34\x12\x04\0\x01\x01\0x", 8));
	CHECK(!memcmp(out, "\x82\x01\0\x55", 4));
	setup(ERROR);
	CHECK(request(out) == -2 && qmi_last_error == 42 && qmi_last_len == 7);
	setup(EMPTY);
	CHECK(request(out) == 0 && !qmi_last_len && !qmi_last_error);
	setup(TRUNCATED);
	CHECK(request(out) == 4 && qmi_last_len == 4);
	unsigned int tl;
	CHECK(!tlv_get(out, qmi_last_len, 0x82, &tl));
	setup(DEADLINE);
	CHECK(request(out) == -1 && errno == ETIMEDOUT && clock_ms == 75);
	qmi_stopping = 1;
	CHECK(request(out) == -1 && errno == EINTR);
}

static void data_session(void)
{
	for (int mode = DATA_DOWN; mode <= DATA_ERROR; mode++) {
		char *argv[] = { "connect", "-a", "fixture", "-m", "5", NULL };
		setup(mode);
		CHECK(cmd_connect(5, argv) == (mode == DATA_STOP ? 0 : 1));
		CHECK(tx_step == (mode == DATA_DOWN ? 4u : mode == DATA_STOP ? 5u : 3u));
		CHECK(qmi_stopping == (mode == DATA_STOP));
		CHECK(qmi_timeout_ms == (mode == DATA_STOP ? 5000 : 75));
	}
}

int main(void)
{
	RUN(tlv_codec);
	RUN(transaction_and_errors);
	RUN(data_session);
	return 0;
}
