// SPDX-License-Identifier: BSD-3-Clause
/*
 * Copyright (c) 2018, Linaro Ltd.
 */
#ifndef TQFTPSERV_INTERNAL_H
#define TQFTPSERV_INTERNAL_H

#include <libqrtr.h>
#include <stdbool.h>
#include <stdint.h>
#include <sys/types.h>

#include "list.h"

enum {
	OP_RRQ = 1,
	OP_WRQ,
	OP_DATA,
	OP_ACK,
	OP_ERROR,
	OP_OACK,
};

/* RFC 1350: TFTP Error Codes */
enum tftp_error {
	TFTP_ERROR_UNDEF = 0,		/* Not defined, see error message */
	TFTP_ERROR_ENOENT = 1,		/* File not found */
	TFTP_ERROR_EACCESS = 2,		/* Access violation */
	TFTP_ERROR_ENOSPACE = 3,	/* Disk full or allocation exceeded */
	TFTP_ERROR_EBADOP = 4,		/* Illegal TFTP operation */
	TFTP_ERROR_EBADID = 5,		/* Unknown transfer ID */
	TFTP_ERROR_EEXISTS = 6,		/* File already exists */
	TFTP_ERROR_ENOUSER = 7,		/* No such user */
	TFTP_ERROR_EOPTNEG = 8,		/* Option negotiation failed (RFC 2347) */
	ERROR_END_OF_TRANSFER = 9,	/* Custom: End of transfer (not an error) */
};

struct tftp_client {
	struct list_head node;

	struct sockaddr_qrtr sq;

	int sock;
	int fd;

	size_t block;

	size_t blksize;
	size_t rsize;
	size_t wsize;
	unsigned int timeoutms;
	off_t seek;

	uint8_t *blk_buf;
	uint8_t *rw_buf;
	size_t rw_buf_size;
	size_t blk_offset;
	uint16_t blk_expected;
};

void log_debug(const char *fmt, ...);
void log_err(const char *fmt, ...);
void log_info(const char *fmt, ...);

int tftp_send_error(int sock, enum tftp_error code, const char *msg);
void tftp_send_error_to(struct sockaddr_qrtr *sq, enum tftp_error code, const char *msg);
ssize_t tftp_send_data(struct tftp_client *client,
                       unsigned int block, size_t offset, size_t response_size);
int tftp_send_ack(int sock, int block);
int tftp_send_oack(int sock, size_t *blocksize, size_t *tsize,
                   size_t *wsize, unsigned int *timeoutms, size_t *rsize, off_t *seek);
int parse_options(const char *buf, size_t len, size_t *blksize,
                  ssize_t *tsize, size_t *wsize, unsigned int *timeoutms,
                  size_t *rsize, off_t *seek);

void handle_rrq(const char *buf, size_t len, struct sockaddr_qrtr *sq, struct list_head *readers);
void handle_wrq(const char *buf, size_t len, struct sockaddr_qrtr *sq, struct list_head *writers);
int handle_reader(struct tftp_client *client);
int handle_writer(struct tftp_client *client);
void client_close_and_free(struct tftp_client *client);

#endif
