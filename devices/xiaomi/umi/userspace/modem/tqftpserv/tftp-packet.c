// SPDX-License-Identifier: BSD-3-Clause
/*
 * Copyright (c) 2018, Linaro Ltd.
 */
/* TFTP wire replies and option negotiation. */
#include <arpa/inet.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "tftp-internal.h"

/* RFC 2348: TFTP Blocksize Option - valid range 8 to 65464 bytes */
#define MIN_BLKSIZE 8
#define MAX_BLKSIZE 65464

/* RFC 7440: TFTP Windowsize Option - valid range 1 to 65535 */
#define MIN_WSIZE 1
#define MAX_WSIZE 65535

/* Reasonable limits for custom options */
#define MAX_RSIZE (100 * 1024 * 1024)  /* 100 MB */
#define MIN_TIMEOUTMS 1
#define MAX_TIMEOUTMS 255000  /* 255 seconds */
#define MIN_SEEK 0

int tftp_send_error(int sock, enum tftp_error code, const char *msg)
{
	size_t len;
	char *buf;
	int rc;

	len = 4 + strlen(msg) + 1;

	buf = calloc(1, len);
	if (!buf)
		return -1;

	*(uint16_t *)buf = htons(OP_ERROR);
	*(uint16_t *)(buf + 2) = htons(code);
	memcpy(buf + 4, msg, len - 4);

	rc = send(sock, buf, len, 0);
	free(buf);
	return rc;
}

/**
 * tftp_send_error_to() - send TFTP ERROR packet to a remote address
 * @sq: remote address to send error to
 * @code: TFTP error code
 * @msg: error message string
 *
 * Creates a temporary socket, connects to the remote address, sends an
 * ERROR packet, and closes the socket. This is used when we need to send
 * an error before establishing a client session.
 */
void tftp_send_error_to(struct sockaddr_qrtr *sq, enum tftp_error code, const char *msg)
{
	int sock;
	int ret;

	sock = qrtr_open(0);
	if (sock < 0)
		return;

	ret = connect(sock, (struct sockaddr *)sq, sizeof(*sq));
	if (ret >= 0)
		tftp_send_error(sock, code, msg);

	close(sock);
}

ssize_t tftp_send_data(struct tftp_client *client,
			      unsigned int block, size_t offset, size_t response_size)
{
	ssize_t len;
	size_t send_len;
	uint8_t *buf = client->blk_buf;
	uint8_t *p = buf;

	*p++ = 0;
	*p++ = OP_DATA;

	*p++ = (block >> 8) & 0xff;
	*p++ = block & 0xff;

	len = pread(client->fd, p, client->blksize, offset);
	if (len < 0) {
		log_err("failed to read data: %s\n", strerror(errno));
		tftp_send_error(client->sock, TFTP_ERROR_UNDEF, "Read error");
		return len;
	}

	p += len;

	/* If rsize was set, we should limit the data in the response to n bytes */
	if (response_size != 0) {
		/* Header (4 bytes) + data size */
		send_len = 4 + response_size;
		if (send_len > p - buf) {
			log_err("requested data of %ld bytes but only read %ld bytes from file, rejecting\n",
				response_size, len);
			return -EINVAL;
		}
	} else {
		send_len = p - buf;
	}

	log_debug("Sending %zd bytes of DATA to %d:%d\n", send_len, client->sq.sq_node, client->sq.sq_port);
	return send(client->sock, buf, send_len, 0);
}


int tftp_send_ack(int sock, int block)
{
	struct {
		uint16_t opcode;
		uint16_t block;
	} ack = { htons(OP_ACK), htons(block) };

	return send(sock, &ack, sizeof(ack), 0);
}

int tftp_send_oack(int sock, size_t *blocksize, size_t *tsize,
			  size_t *wsize, unsigned int *timeoutms, size_t *rsize,
			  off_t *seek)
{
	char buf[512];
	char *end = buf + sizeof(buf);
	char *p = buf;
	int n;

	*p++ = 0;
	*p++ = OP_OACK;

	if (blocksize) {
		if (p + 8 >= end)
			return -1;
		memcpy(p, "blksize", 8);
		p += 8;

		n = snprintf(p, end - p, "%zd", *blocksize);
		if (n < 0 || n >= end - p)
			return -1;
		p += n;
		*p++ = '\0';
	}

	if (timeoutms) {
		if (p + 10 >= end)
			return -1;
		memcpy(p, "timeoutms", 10);
		p += 10;

		n = snprintf(p, end - p, "%d", *timeoutms);
		if (n < 0 || n >= end - p)
			return -1;
		p += n;
		*p++ = '\0';
	}

	if (tsize && *tsize != -1) {
		if (p + 6 >= end)
			return -1;
		memcpy(p, "tsize", 6);
		p += 6;

		n = snprintf(p, end - p, "%zd", *tsize);
		if (n < 0 || n >= end - p)
			return -1;
		p += n;
		*p++ = '\0';
	}

	if (wsize) {
		if (p + 6 >= end)
			return -1;
		memcpy(p, "wsize", 6);
		p += 6;

		n = snprintf(p, end - p, "%zd", *wsize);
		if (n < 0 || n >= end - p)
			return -1;
		p += n;
		*p++ = '\0';
	}

	if (rsize) {
		if (p + 6 >= end)
			return -1;
		memcpy(p, "rsize", 6);
		p += 6;

		n = snprintf(p, end - p, "%zd", *rsize);
		if (n < 0 || n >= end - p)
			return -1;
		p += n;
		*p++ = '\0';
	}

	if (seek) {
		if (p + 5 >= end)
			return -1;
		memcpy(p, "seek", 5);
		p += 5;

		n = snprintf(p, end - p, "%zd", (size_t)*seek);
		if (n < 0 || n >= end - p)
			return -1;
		p += n;
		*p++ = '\0';
	}

	return send(sock, buf, p - buf, 0);
}

int parse_options(const char *buf, size_t len, size_t *blksize,
			 ssize_t *tsize, size_t *wsize, unsigned int *timeoutms,
			 size_t *rsize, off_t *seek)
{
	const char *opt, *value;
	long long parsed_val;
	const char *end = buf + len;
	const char *p = buf;
	size_t value_len;
	size_t opt_len;
	char *endptr;

	while (p < end) {
		/* Ensure option string is null-terminated within buffer */
		opt = p;
		opt_len = strnlen(opt, end - p);
		if (opt_len == (size_t)(end - p)) {
			log_err("Malformed options: option not null-terminated\n");
			return -1;
		}
		p += opt_len + 1;

		/* Ensure we have space for value string */
		if (p >= end) {
			log_err("Malformed options: missing value\n");
			return -1;
		}

		/* Ensure value string is null-terminated within buffer */
		value = p;
		value_len = strnlen(value, end - p);
		if (value_len == (size_t)(end - p)) {
			log_err("Malformed options: value not null-terminated\n");
			return -1;
		}
		p += value_len + 1;

		/*
		 * blksize: block size - how many bytes to send at once
		 * timeoutms: timeout in milliseconds
		 * tsize: total size - request to get file size in bytes
		 * rsize: read size - how many bytes to send, not full file
		 * wsize: window size - how many blocks to send without ACK
		 * seek: offset from beginning of file in bytes to start reading
		 */
		if (!strcmp(opt, "blksize")) {
			errno = 0;
			parsed_val = strtoll(value, &endptr, 10);
			if (errno != 0 || *endptr != '\0' || parsed_val < MIN_BLKSIZE || parsed_val > MAX_BLKSIZE) {
				log_err("Invalid blksize value '%s' (must be %d-%d)\n",
					value, MIN_BLKSIZE, MAX_BLKSIZE);
				return -1;
			}
			*blksize = (size_t)parsed_val;
		} else if (!strcmp(opt, "timeoutms")) {
			errno = 0;
			parsed_val = strtoll(value, &endptr, 10);
			if (errno != 0 || *endptr != '\0' || parsed_val < MIN_TIMEOUTMS || parsed_val > MAX_TIMEOUTMS) {
				log_err("Invalid timeoutms value '%s' (must be %d-%d)\n",
					value, MIN_TIMEOUTMS, MAX_TIMEOUTMS);
				return -1;
			}
			*timeoutms = (unsigned int)parsed_val;
		} else if (!strcmp(opt, "tsize")) {
			errno = 0;
			parsed_val = strtoll(value, &endptr, 10);
			if (errno != 0 || *endptr != '\0' || parsed_val < 0) {
				log_err("Invalid tsize value '%s'\n", value);
				return -1;
			}
			*tsize = (ssize_t)parsed_val;
		} else if (!strcmp(opt, "rsize")) {
			errno = 0;
			parsed_val = strtoll(value, &endptr, 10);
			if (errno != 0 || *endptr != '\0' || parsed_val < 1 || parsed_val > MAX_RSIZE) {
				log_err("Invalid rsize value '%s' (must be 1-%d)\n",
					value, MAX_RSIZE);
				return -1;
			}
			*rsize = (size_t)parsed_val;
		} else if (!strcmp(opt, "wsize")) {
			errno = 0;
			parsed_val = strtoll(value, &endptr, 10);
			if (errno != 0 || *endptr != '\0' || parsed_val < MIN_WSIZE || parsed_val > MAX_WSIZE) {
				log_err("Invalid wsize value '%s' (must be %d-%d)\n",
					value, MIN_WSIZE, MAX_WSIZE);
				return -1;
			}
			*wsize = (size_t)parsed_val;
		} else if (!strcmp(opt, "seek")) {
			errno = 0;
			parsed_val = strtoll(value, &endptr, 10);
			if (errno != 0 || *endptr != '\0' || parsed_val < MIN_SEEK) {
				log_err("Invalid seek value '%s' (must be >= %d)\n",
					value, MIN_SEEK);
				return -1;
			}
			*seek = (off_t)parsed_val;
		} else {
			log_err("Ignoring unknown option '%s' with value '%s'\n", opt, value);
		}
	}

	return 0;
}
