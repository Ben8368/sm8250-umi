// SPDX-License-Identifier: BSD-3-Clause
/*
 * Copyright (c) 2018, Linaro Ltd.
 */
/* Open and initialize client transfers from incoming requests. */
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "tftp-internal.h"
#include "translate.h"

void handle_rrq(const char *buf, size_t len, struct sockaddr_qrtr *sq, struct list_head *readers)
{
	struct tftp_client *client;
	const char *filename;
	const char *mode;
	const char *p;
	const char *end = buf + len;
	size_t filename_len, mode_len;
	ssize_t tsize = -1;
	size_t blksize = 512;
	unsigned int timeoutms = 1000;
	size_t rsize = 0;
	size_t wsize = 1;
	off_t seek = -1;
	bool do_oack = false;
	int sock;
	int ret;
	int fd;

	p = buf + 2;

	/* Parse filename - ensure it's NUL-terminated within buffer */
	filename = p;
	filename_len = strnlen(filename, end - p);
	if (filename_len == (size_t)(end - p)) {
		log_err("RRQ: filename not NUL-terminated\n");
		return;
	}
	p += filename_len + 1;

	/* Parse mode - ensure it's NUL-terminated within buffer */
	if (p >= end) {
		log_err("RRQ: truncated packet, missing mode\n");
		return;
	}
	mode = p;
	mode_len = strnlen(mode, end - p);
	if (mode_len == (size_t)(end - p)) {
		log_err("RRQ: mode not NUL-terminated\n");
		return;
	}
	p += mode_len + 1;

	if (strcasecmp(mode, "octet")) {
		log_err("RRQ: unsupported mode '%s', rejecting\n", mode);
		tftp_send_error_to(sq, TFTP_ERROR_EBADOP, "Only octet mode supported");
		return;
	}

	/* Validate filename for path traversal attacks */
	if (sanitize_path(filename) < 0) {
		log_err("read with invalid filename requested from %d:%d: %s\n",
			sq->sq_node, sq->sq_port, filename);
		tftp_send_error_to(sq, TFTP_ERROR_EACCESS, "Access violation");
		return;
	}

	if (p < buf + len) {
		do_oack = true;
		ret = parse_options(p, len - (p - buf), &blksize, &tsize, &wsize,
				    &timeoutms, &rsize, &seek);
		if (ret < 0) {
			log_err("Invalid options in RRQ, rejecting\n");
			tftp_send_error_to(sq, TFTP_ERROR_EOPTNEG, "Option negotiation failed");
			return;
		}
	}

	log_debug("read request for %s (mode: %s, rsize: %d, seek: %d) from %d:%d\n",
		  filename, mode, rsize, seek, sq->sq_node, sq->sq_port);

	sock = qrtr_open(0);
	if (sock < 0) {
		log_err("unable to create new qrtr socket, reject\n");
		return;
	}

	ret = connect(sock, (struct sockaddr *)sq, sizeof(*sq));
	if (ret < 0) {
		log_err("unable to connect new qrtr socket to remote\n");
		goto out_close_sock;
		return;
	}

	fd = translate_open(filename, O_RDONLY);
	if (fd < 0) {
		log_err("unable to open %s (%d), reject\n", filename, errno);
		tftp_send_error(sock, TFTP_ERROR_ENOENT, "file not found");
		goto out_close_sock;
		return;
	}

	if (tsize != -1) {
		tsize = lseek(fd, 0, SEEK_END);
		if (tsize < 0) {
			log_err("unable to determine file size for %s: %s\n",
				filename, strerror(errno));
			tftp_send_error(sock, TFTP_ERROR_UNDEF, "Cannot determine file size");
			goto out_close_sock;
			return;
		}
		/* Reset file position to beginning */
		lseek(fd, 0, SEEK_SET);
	}

	client = calloc(1, sizeof(*client));
	if (!client) {
		log_err("Memory allocation failure\n");
		tftp_send_error(sock, TFTP_ERROR_UNDEF, "Resources temporarily unavailable");
		/* client is NULL; free(NULL) is a no-op, fd and sock get closed */
		goto out_free_client;
	}
	client->sq = *sq;
	client->sock = sock;
	client->fd = fd;
	client->blksize = blksize;
	client->rsize = rsize;
	client->wsize = wsize;
	client->timeoutms = timeoutms;
	client->seek = seek < 0 ? 0 : seek;
	client->rw_buf_size = blksize * wsize;

	client->blk_buf = calloc(1, blksize + 4);
	if (!client->blk_buf) {
		log_err("Memory allocation failure\n");
		tftp_send_error(sock, TFTP_ERROR_UNDEF, "Resources temporarily unavailable");
		goto out_free_client;
		return;
	}

	client->rw_buf = calloc(1, client->rw_buf_size);
	if (!client->rw_buf) {
		log_err("Memory allocation failure\n");
		tftp_send_error(sock, TFTP_ERROR_UNDEF, "Resources temporary unavailable");
		goto out_free_blk_buf;
		return;
	}

	log_info("%s opened for reading from %d:%d\n", filename, sq->sq_node, sq->sq_port);

	list_add(readers, &client->node);

	if (do_oack) {
		tftp_send_oack(client->sock, &blksize,
			       (size_t *)&tsize,
			       wsize ? &wsize : NULL,
			       &client->timeoutms,
			       rsize ? &rsize : NULL,
			       seek >= 0 ? &seek : NULL);
	} else {
		tftp_send_data(client, 1, 0, 0);
	}

	return;

out_free_blk_buf:
	free(client->blk_buf);
out_free_client:
	free(client);
	close(fd);
out_close_sock:
	close(sock);
}

void handle_wrq(const char *buf, size_t len, struct sockaddr_qrtr *sq, struct list_head *writers)
{
	struct tftp_client *client;
	const char *filename;
	const char *mode;
	const char *p;
	const char *end = buf + len;
	size_t filename_len, mode_len;
	ssize_t tsize = -1;
	size_t blksize = 512;
	unsigned int timeoutms = 1000;
	size_t rsize = 0;
	size_t wsize = 1;
	off_t seek = -1;
	bool do_oack = false;
	int sock;
	int ret;
	int fd;

	p = buf + 2;

	/* Parse filename - ensure it's NUL-terminated within buffer */
	filename = p;
	filename_len = strnlen(filename, end - p);
	if (filename_len == (size_t)(end - p)) {
		log_err("WRQ: filename not NUL-terminated\n");
		return;
	}
	p += filename_len + 1;

	/* Parse mode - ensure it's NUL-terminated within buffer */
	if (p >= end) {
		log_err("WRQ: truncated packet, missing mode\n");
		return;
	}
	mode = p;
	mode_len = strnlen(mode, end - p);
	if (mode_len == (size_t)(end - p)) {
		log_err("WRQ: mode not NUL-terminated\n");
		return;
	}
	p += mode_len + 1;

	if (strcasecmp(mode, "octet")) {
		log_err("WRQ: unsupported mode '%s', rejecting\n", mode);
		tftp_send_error_to(sq, TFTP_ERROR_EBADOP, "Only octet mode supported");
		return;
	}

	log_debug("write request for %s (%s) from %d:%d\n", filename, mode, sq->sq_node, sq->sq_port);

	/* Validate filename for path traversal attacks */
	if (sanitize_path(filename) < 0) {
		log_err("write with invalid filename requested from %d:%d: %s\n",
			sq->sq_node, sq->sq_port, filename);
		tftp_send_error_to(sq, TFTP_ERROR_EACCESS, "Access violation");
		return;
	}

	if (p < buf + len) {
		do_oack = true;
		ret = parse_options(p, len - (p - buf), &blksize, &tsize, &wsize,
				    &timeoutms, &rsize, &seek);
		if (ret < 0) {
			log_err("Invalid options in WRQ, rejecting\n");
			tftp_send_error_to(sq, TFTP_ERROR_EOPTNEG, "Option negotiation failed");
			return;
		}
	}

	fd = translate_open(filename, O_WRONLY | O_CREAT);
	if (fd < 0) {
		log_debug("unable to open %s (%d), reject\n", filename, errno);
		tftp_send_error_to(sq, TFTP_ERROR_EACCESS, "Access violation");
		return;
	}

	sock = qrtr_open(0);
	if (sock < 0) {
		log_err("unable to create new qrtr socket, reject\n");
		goto out_close_fd;
		return;
	}

	ret = connect(sock, (struct sockaddr *)sq, sizeof(*sq));
	if (ret < 0) {
		log_err("unable to connect new qrtr socket to remote\n");
		goto out_close_sock;
		return;
	}

	client = calloc(1, sizeof(*client));
	if (!client) {
		log_err("Memory allocation failure\n");
		tftp_send_error(sock, TFTP_ERROR_UNDEF, "Resources temporary unavailable");
		/* client is NULL; free(NULL) is a no-op, fd and sock get closed */
		goto out_free_client;
	}
	client->sq = *sq;
	client->sock = sock;
	client->fd = fd;
	client->blksize = blksize;
	client->rsize = rsize;
	client->wsize = wsize;
	client->timeoutms = timeoutms;
	client->seek = seek < 0 ? 0 : seek;
	client->rw_buf_size = blksize * wsize;
	client->blk_expected = 1;

	client->blk_buf = calloc(1, blksize + 4);
	if (!client->blk_buf) {
		log_err("Memory allocation failure\n");
		tftp_send_error(sock, TFTP_ERROR_UNDEF, "Resources temporary unavailable");
		goto out_free_client;
		return;
	}

	client->rw_buf = calloc(1, client->rw_buf_size);
	if (!client->rw_buf) {
		log_err("Memory allocation failure\n");
		tftp_send_error(sock, TFTP_ERROR_UNDEF, "Resources temporary unavailable");
		goto out_free_blk_buf;
		return;
	}

	log_info("%s opened for writing from %d:%d\n", filename, sq->sq_node, sq->sq_port);

	list_add(writers, &client->node);

	if (do_oack) {
		tftp_send_oack(client->sock, &blksize,
			       (size_t *)&tsize,
			       wsize ? &wsize : NULL,
			       &client->timeoutms,
			       rsize ? &rsize : NULL,
			       seek >= 0 ? &seek : NULL);
	} else {
		tftp_send_data(client, 1, 0, 0);
	}

	return;

out_free_blk_buf:
	free(client->blk_buf);
out_free_client:
	free(client);
out_close_fd:
	close(fd);
out_close_sock:
	close(sock);
}
