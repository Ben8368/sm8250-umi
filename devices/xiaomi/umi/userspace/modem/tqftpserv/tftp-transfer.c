// SPDX-License-Identifier: BSD-3-Clause
/*
 * Copyright (c) 2018, Linaro Ltd.
 */
/* Per-client read and write transfer state machines. */
#include <arpa/inet.h>
#include <errno.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "tftp-internal.h"

int handle_reader(struct tftp_client *client)
{
	struct sockaddr_qrtr sq;
	uint16_t block;
	uint16_t last;
	char buf[128];
	socklen_t sl;
	ssize_t len;
	ssize_t n = 0;
	int opcode;
	int ret;

	sl = sizeof(sq);
	/* Reserve one byte so the ERROR message can be NUL-terminated below */
	len = recvfrom(client->sock, buf, sizeof(buf) - 1, 0, (void *)&sq, &sl);
	if (len < 0) {
		ret = -errno;
		if (ret != -ENETRESET)
			log_err("recvfrom failed when handling reader: %d\n", ret);
		return -1;
	}

	/* Drop unsolicited messages */
	if (sq.sq_node != client->sq.sq_node ||
	    sq.sq_port != client->sq.sq_port) {
		log_debug("Discarding spoofed message\n");
		return -1;
	}

	/* Need at least opcode and block/error fields */
	if (len < 4) {
		log_err("Received short packet (%zd bytes) from %d:%d\n",
			len, sq.sq_node, sq.sq_port);
		return -1;
	}

	opcode = buf[0] << 8 | buf[1];
	if (opcode == OP_ERROR) {
		buf[len] = '\0';
		int err = buf[2] << 8 | buf[3];
		/* "End of Transfer" is not an error, used with stat(2)-like calls */
		if (err == ERROR_END_OF_TRANSFER)
			log_info("Reader received end of transfer from %d:%d\n", sq.sq_node, sq.sq_port);
		else
			log_err("Remote returned an error: %d - %s\n", err, buf + 4);
		return -1;
	} else if (opcode != OP_ACK) {
		log_err("Expected ACK, got %d\n", opcode);
		tftp_send_error(client->sock, TFTP_ERROR_EBADOP, "Expected ACK opcode");
		return -1;
	}

	last = buf[2] << 8 | buf[3];
	log_debug("Got ack for %d from %d:%d\n", last, sq.sq_node, sq.sq_port);

	/* We've sent enough data for rsize already */
	if (last * client->blksize > client->rsize)
		return 0;

	for (block = last; block < last + client->wsize; block++) {
		size_t offset = client->seek + block * client->blksize;
		size_t response_size = 0;
		/* Check if need to limit response size based for requested rsize */
		if ((block + 1) * client->blksize > client->rsize)
			response_size = client->rsize % client->blksize;

		n = tftp_send_data(client, block + 1,
				   offset, response_size);
		if (n < 0) {
			log_err("Sent block %d failed: %zd\n", block + 1, n);
			break;
		}
		log_debug("Sent block %d of %zd to %d:%d\n", block + 1, n, sq.sq_node, sq.sq_port);
		if (n == 0)
			break;
		/* We've sent enough data for rsize already */
		if ((block + 1) * client->blksize > client->rsize)
			break;
	}

	return 1;
}

int handle_writer(struct tftp_client *client)
{
	struct sockaddr_qrtr sq;
	uint16_t block;
	size_t payload;
	uint8_t *buf = client->blk_buf;
	socklen_t sl;
	ssize_t len;
	int opcode;
	int ret;

	sl = sizeof(sq);
	len = recvfrom(client->sock, buf, client->blksize + 4, 0, (void *)&sq, &sl);
	if (len < 0) {
		ret = -errno;
		if (ret != -ENETRESET)
			log_err("recvfrom failed when handling writer: %d\n", ret);
		return -1;
	}

	/* Drop unsolicited messages */
	if (sq.sq_node != client->sq.sq_node ||
	    sq.sq_port != client->sq.sq_port)
		return -1;

	/*
	 * Need at least opcode and block fields; without this a short packet
	 * makes payload (len - 4) underflow and the memcpy below runs wild.
	 */
	if (len < 4) {
		log_err("Received short packet (%zd bytes) from %d:%d\n",
			len, sq.sq_node, sq.sq_port);
		tftp_send_error(client->sock, TFTP_ERROR_EBADOP, "Malformed packet");
		return -1;
	}

	opcode = buf[0] << 8 | buf[1];
	block = buf[2] << 8 | buf[3];
	if (opcode != OP_DATA) {
		log_err("Expected DATA opcode, got %d\n", opcode);
		tftp_send_error(client->sock, TFTP_ERROR_EBADOP, "Expected DATA opcode");
		return -1;
	}

	payload = len - 4;
	buf += 4;

	/* Check if we recieved expected block */
	if (block != client->blk_expected) {
		uint16_t blk_expected = client->blk_expected;

		log_err("Block number out of sequence: %d (expected %d)\n", block, blk_expected);
		tftp_send_error(client->sock, TFTP_ERROR_EBADOP, "Block number out of sequence");

		/* Set blk_expected to beginning of current window */
		if ((blk_expected % client->wsize) == 0)
			blk_expected -= client->wsize + 1;
		else
			blk_expected -= (blk_expected % client->wsize) - 1;

		client->blk_expected = blk_expected;
		client->blk_offset = 0;

		return -1;
	}

	client->blk_expected++;

	/* Copy the data to the destination buffer */
	memcpy(client->rw_buf + client->blk_offset, buf, payload);
	client->blk_offset += payload;

	/* Write to file if all the wsize blocks are recieved
	 * or received buffer that is less than blksize */
	if ((block % client->wsize == 0) || (payload < client->blksize)) {
		ret = write(client->fd, client->rw_buf, client->blk_offset);
		if (ret < 0) {
			log_err("failed to write data: %s\n", strerror(errno));
			tftp_send_error(client->sock, TFTP_ERROR_ENOSPACE, "Disk full or write error");
			return -1;
		}

		client->blk_offset = 0;
		tftp_send_ack(client->sock, block);
	}

	return payload == client->blksize ? 1 : 0;
}

void client_close_and_free(struct tftp_client *client)
{
	list_del(&client->node);
	close(client->sock);
	close(client->fd);
	free (client->blk_buf);
	free (client->rw_buf);
	free(client);
}
