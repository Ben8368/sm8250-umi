// SPDX-License-Identifier: BSD-3-Clause
#define _GNU_SOURCE
/* Exercise the real private handlers without running the QRTR listener. */
#define main tqftpserv_main
#include "../tqftpserv/tqftpserv.c"
#undef main

#include "fixture.h"

static int peer = -1;
static int server = -1;
static int recv_error;
static struct sockaddr_qrtr client_addr = { .sq_family = AF_QIPCRTR, .sq_node = 3, .sq_port = 19 };

int __wrap_qrtr_open(int port)
{
	int pair[2];
	CHECK(port == 0 && peer < 0);
	CHECK(socketpair(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0, pair) == 0);
	peer = pair[0];
	server = pair[1];
	return server;
}

int __wrap_connect(int fd, const struct sockaddr *addr, socklen_t len)
{
	const struct sockaddr_qrtr *sq = (const void *)addr;
	CHECK(fd == server && len == sizeof(*sq));
	CHECK(sq->sq_family == AF_QIPCRTR && sq->sq_node == client_addr.sq_node && sq->sq_port == client_addr.sq_port);
	return 0; /* The AF_UNIX pair is already connected. */
}

ssize_t __wrap_recvfrom(int fd, void *buf, size_t len, int flags,
		       struct sockaddr *addr, socklen_t *addrlen)
{
	CHECK(fd == server && *addrlen == sizeof(client_addr));
	if (recv_error) {
		errno = recv_error;
		recv_error = 0;
		return -1;
	}
	memcpy(addr, &client_addr, *addrlen);
	return recv(fd, buf, len, flags);
}

int __real_open(const char *path, int flags, ...);
int __wrap_open(const char *path, int flags, ...)
{
	/* translate.c still uses its own path policy and real openat2. */
	CHECK(flags == (O_PATH | O_DIRECTORY | O_CLOEXEC));
	if (!strcmp(path, "/usr/lib/firmware/qcom/sdx55m/tftp"))
		return __real_open("readonly-fixture", flags);
	CHECK(!strcmp(path, "/run/umi-modem-tftp"));
	return __real_open("runtime-fixture", flags);
}

static void packet(const void *expected, size_t len)
{
	uint8_t buf[256];
	CHECK(recv(peer, buf, sizeof(buf), 0) == (ssize_t)len);
	CHECK(!memcmp(buf, expected, len));
}

static void error_packet(int code)
{
	uint8_t buf[256];
	ssize_t n = recv(peer, buf, sizeof(buf), 0);
	CHECK(n >= 5 && buf[0] == 0 && buf[1] == OP_ERROR && buf[2] == 0 && buf[3] == code && !buf[n - 1]);
}

static void close_peer(void)
{
	CHECK(fcntl(server, F_GETFD) == -1 && errno == EBADF);
	CHECK(close(peer) == 0);
	peer = -1;
}

static void cleanup(struct list_head *list, struct tftp_client *client)
{
	int fd = client->fd;
	client_close_and_free(client);
	CHECK(list_empty(list));
	CHECK(fcntl(fd, F_GETFD) == -1 && errno == EBADF);
	close_peer();
}

static void read_transfer(void)
{
	const char rrq[] = "\0\1/readonly/firmware/server_check.txt\0octet\0"
		"blksize\0" "8\0" "tsize\0" "0\0" "rsize\0" "5\0" "timeoutms\0" "40\0";
	const char ack0[] = "\0\4\0\0", ack1[] = "\0\4\0\1";
	const char data[] = "\0\3\0\1abcde";
	uint8_t oack[256];

	handle_rrq(rrq, sizeof(rrq) - 1, &client_addr);
	CHECK(!list_empty(&readers));
	struct tftp_client *c = list_entry(readers.next, struct tftp_client, node);
	CHECK(c->blksize == 8 && c->timeoutms == 40 && c->rsize == 5);
	ssize_t n = recv(peer, oack, sizeof(oack), 0);
	const char block_opt[] = "blksize\0" "8\0", size_opt[] = "tsize\0" "5\0";
	CHECK(n > 2 && oack[0] == 0 && oack[1] == OP_OACK);
	CHECK(memmem(oack + 2, n - 2, block_opt, sizeof(block_opt) - 1));
	CHECK(memmem(oack + 2, n - 2, size_opt, sizeof(size_opt) - 1));
	/* A duplicate ACK retransmits the same first block. */
	for (int i = 0; i < 2; i++) {
		CHECK(send(peer, ack0, sizeof(ack0) - 1, 0) == 4);
		CHECK(handle_reader(c) == 1);
		packet(data, sizeof(data) - 1);
	}
	CHECK(send(peer, ack1, sizeof(ack1) - 1, 0) == 4 && handle_reader(c) == 0);
	cleanup(&readers, c);
}

static void write_transfer(void)
{
	const char wrq[] = "\0\2/readwrite/mcfg.tmp\0octet\0" "blksize\0" "8\0" "tsize\0" "5\0";
	const char data[] = "\0\3\0\1abcde", ack[] = "\0\4\0\1";
	uint8_t buf[256];

	handle_wrq(wrq, sizeof(wrq) - 1, &client_addr);
	CHECK(!list_empty(&writers));
	struct tftp_client *c = list_entry(writers.next, struct tftp_client, node);
	CHECK(recv(peer, buf, sizeof(buf), 0) > 2 && buf[0] == 0 && buf[1] == OP_OACK);
	CHECK(send(peer, data, sizeof(data) - 1, 0) == 9 && handle_writer(c) == 0);
	packet(ack, sizeof(ack) - 1);
	cleanup(&writers, c);
	int fd = __real_open("runtime-fixture/mcfg.tmp", O_RDONLY);
	CHECK(fd >= 0 && read(fd, buf, sizeof(buf)) == 5 && !memcmp(buf, "abcde", 5) && close(fd) == 0);
}

static void rejected_requests_and_cleanup(void)
{
	const char wrq[] = "\0\2/readwrite/mcfg.tmp\0octet\0" "blksize\0" "8\0";
	const char short_packet[] = "\0\3";
	const char no_mode[] = "\0\1/readonly/firmware/server_check.txt\0";
	const char bad_mode[] = "\0\1/readonly/firmware/server_check.txt\0netascii\0";
	uint8_t buf[256];

	CHECK(sanitize_path("/readonly/firmware/server_check.txt") == 0);
	CHECK(sanitize_path("relative") == -1 && sanitize_path("/readonly//fixture") == -1);
	CHECK(translate_open("/readwrite/ordinary.txt", O_RDONLY) == -1 && errno == EACCES);
	CHECK(symlink("../server_check.txt", "readonly-fixture/modem_pr/link") == 0);
	CHECK(translate_open("/readonly/firmware/modem_pr/link", O_RDONLY) == -1 && errno == ELOOP);
	handle_rrq(no_mode, sizeof(no_mode) - 1, &client_addr);
	CHECK(list_empty(&readers) && peer == -1);
	handle_rrq(bad_mode, sizeof(bad_mode) - 1, &client_addr);
	CHECK(list_empty(&readers));
	error_packet(TFTP_ERROR_EBADOP);
	close_peer();
	handle_wrq(wrq, sizeof(wrq) - 1, &client_addr);
	CHECK(!list_empty(&writers) && recv(peer, buf, sizeof(buf), 0) > 2);
	struct tftp_client *c = list_entry(writers.next, struct tftp_client, node);
	/* Inject a transport timeout at the receive boundary. */
	recv_error = ETIMEDOUT;
	CHECK(handle_writer(c) == -1 && !recv_error);
	CHECK(send(peer, short_packet, sizeof(short_packet) - 1, 0) == 2 && handle_writer(c) == -1);
	error_packet(TFTP_ERROR_EBADOP);
	cleanup(&writers, c);
}

static void idle_expiry(void)
{
	const char rrq[] = "\0\1/readonly/firmware/server_check.txt\0octet\0timeoutms\0" "1\0";
	const char wrq[] = "\0\2/readwrite/mcfg.tmp\0octet\0timeoutms\0" "2000\0";
	struct list_head *queues[] = { &readers, &writers };

	for (int i = 0; i < 2; i++) {
		fd_set set;
		int nfds = -1;
		int64_t wait = -1, interval = i ? 10000 : 5000;
		uint8_t buf[256];

		FD_ZERO(&set);
		if (i)
			handle_wrq(wrq, sizeof(wrq) - 1, &client_addr);
		else
			handle_rrq(rrq, sizeof(rrq) - 1, &client_addr);
		CHECK(!list_empty(queues[i]));
		ssize_t n = recv(peer, buf, sizeof(buf), 0);
		CHECK(n > 2 && buf[1] == OP_OACK && !memmem(buf, n, "tsize", 5));
		struct tftp_client *c = list_entry(queues[i]->next, struct tftp_client, node);
		int fd = c->fd;
		CHECK(c->expires_ms > 0);
		renew_client(c, 0);
		collect_clients(queues[i], interval - 1, &set, &nfds, &wait);
		CHECK(wait == 1 && nfds == server && FD_ISSET(server, &set));
		renew_client(c, interval - 1);
		wait = -1;
		collect_clients(queues[i], interval, &set, &nfds, &wait);
		CHECK(wait == interval - 1 && !list_empty(queues[i]));
		wait = -1;
		collect_clients(queues[i], interval * 2 - 1, &set, &nfds, &wait);
		CHECK(wait == -1 && list_empty(queues[i]));
		CHECK(fcntl(fd, F_GETFD) == -1 && errno == EBADF);
		close_peer();
	}
}

int main(void)
{
	CHECK(mkdir("readonly-fixture", 0700) == 0 && mkdir("runtime-fixture", 0700) == 0);
	CHECK(mkdir("readonly-fixture/modem_pr", 0700) == 0);
	int fd = __real_open("readonly-fixture/server_check.txt", O_WRONLY | O_CREAT | O_EXCL, 0600);
	CHECK(fd >= 0 && write(fd, "abcde", 5) == 5 && close(fd) == 0);
	RUN(read_transfer);
	RUN(write_transfer);
	RUN(idle_expiry);
	RUN(rejected_requests_and_cleanup);
	return 0;
}
