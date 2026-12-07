// SPDX-License-Identifier: GPL-2.0
/*
 * mi10-qmi: talk QMI to the Mi 10's SDX55 over QRTR, the way Android's QMI
 * framework does. Over QRTR there is no QMUX and no client ids: every
 * socket is one client, and a service is found through the name service.
 *
 *   mi10-qmi [-t MS] lookup [SERVICE]   servers the name service knows
 *   mi10-qmi [-t MS] info               firmware, mode, SIM, network, signal,
 *                                       stored APN, data format (read-only)
 *   mi10-qmi [-t MS] network            one line: registration, RAT, PLMN, signal
 *   mi10-qmi [-t MS] online             set the modem's operating mode to online
 *   mi10-qmi [-t MS] raw SVC MSG [T:HEX...]  one request; prints the reply's TLVs
 *   mi10-qmi dtr DEV                    raise DTR/RTS on an MHI channel device
 *   mi10-qmi [-t MS] connect [-a APN] [-u USER -p PASS [-A pap|chap|both]]
 *            [-e IFACE] [-m MUX] [-H HOOK]
 *       start a data session and hold it: QMAP on the PCIe data endpoint,
 *       WDS bound to mux MUX; runs HOOK (sh -c) with IP, PREFIX, MASK, GW,
 *       DNS1, DNS2 and MTU in the environment once connected; exits 1 when
 *       the session ends, 0 after SIGTERM (stopping the session first)
 *
 * Nothing identifying (IMEI, IMSI, ICCID, phone number) is ever requested.
 * Message and TLV numbers follow libqmi's service definitions.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <unistd.h>

#include "mi10-qmi-data.h"
#include "mi10-qmi-transport.h"

static const char *name(const char *const *names, size_t n, unsigned int v)
{
	static char buf[16];

	if (v < n && names[v])
		return names[v];
	snprintf(buf, sizeof(buf), "%u", v);
	return buf;
}
#define NAME(arr, v) name(arr, sizeof(arr) / sizeof(arr[0]), v)

static void print_str(const char *key, const uint8_t *p, unsigned int l)
{
	printf("%s=", key);
	for (unsigned int i = 0; i < l && p[i]; i++)
		putchar(p[i] >= 0x20 && p[i] < 0x7f ? p[i] : '?');
	putchar('\n');
}

static void print_failure(const char *key, int r)
{
	if (r == -2)
		printf("%s_error=qmi error %u\n", key, qmi_last_error);
	else
		printf("%s_error=%s\n", key, strerror(errno));
}

/* run one request against SERVICE; prints KEY_error on failure */
static int ask(const char *key, unsigned int service, uint16_t msg,
	       const uint8_t *tlv, size_t tlen, uint8_t *resp, size_t rmax)
{
	struct svc s;
	int r;

	if (find_service(service, &s)) {
		printf("%s_error=service %u not registered\n", key, service);
		return -1;
	}
	r = qmi_req(&s, msg, tlv, tlen, resp, rmax);
	if (r < 0)
		print_failure(key, r);
	return r;
}

/* ---- decoders: each takes a reply's TLV area -------------------------- */

static const char *const op_modes[] = {
	"online", "low_power", "factory_test", "offline", "reset",
	"shutting_down", "persistent_low_power", "mode_only_low_power",
};
static const char *const reg_states[] = {
	"not_registered", "registered", "searching", "denied", "unknown",
};
static const char *const attach[] = { "unknown", "attached", "detached" };
static const char *const card_states[] = { "absent", "present", "error" };
static const char *const app_states[] = {
	"unknown", "detected", "pin_required", "puk_required",
	"personalization_check", "pin_blocked", "illegal", "ready",
};
static const char *const pin_states[] = {
	"not_initialized", "enabled_not_verified", "enabled_verified",
	"disabled", "blocked", "permanently_blocked",
};

static const char *radio(int r)
{
	switch (r) {
	case 0: return "none";
	case 1: return "cdma1x";
	case 2: return "evdo";
	case 4: return "gsm";
	case 5: return "umts";
	case 8: return "lte";
	case 9: return "tdscdma";
	case 12: return "5gnr";
	default: return "unknown";
	}
}

static void dec_mode(const uint8_t *b, int len)
{
	unsigned int l;
	const uint8_t *v = tlv_get(b, len, 0x01, &l);

	if (v && l >= 1)
		printf("mode=%s\n", NAME(op_modes, v[0]));
}

/* UIM Get Card Status, TLV 0x10: the first card and its first application */
static void dec_card(const uint8_t *b, int len)
{
	unsigned int l;
	const uint8_t *v = tlv_get(b, len, 0x10, &l), *e;
	unsigned int cards, apps, aid;

	if (!v || l < 9) {
		printf("sim_error=no card status in the reply\n");
		return;
	}
	cards = v[8];
	if (!cards) {
		printf("sim=no_card\n");
		return;
	}
	e = v + l;
	v += 9;				/* card 0 */
	if (v + 6 > e)
		goto short_tlv;
	printf("sim=%s", NAME(card_states, v[0]));
	apps = v[5];
	v += 6;
	if (apps) {
		if (v + 7 > e)
			goto short_tlv;
		aid = v[6];
		if (v + 7 + aid + 7 > e)
			goto short_tlv;
		printf(" app=%s pin1=%s pin1_retries=%u",
		       NAME(app_states, v[1]), NAME(pin_states, v[7 + aid + 1]), v[7 + aid + 2]);
	}
	printf(" cards=%u\n", cards);
	return;
short_tlv:
	printf("\nsim_error=card status shorter than expected\n");
}

/* NAS Get Serving System: TLV 0x01 registration, 0x12 current PLMN */
static void dec_serving(const uint8_t *b, int len, int one_line)
{
	unsigned int l, n;
	const uint8_t *v = tlv_get(b, len, 0x01, &l);

	if (!v || l < 5) {
		printf("network_error=no serving system in the reply\n");
		return;
	}
	n = v[4];
	printf("%s%s", one_line ? "" : "registration=", NAME(reg_states, v[0]));
	if (!one_line)
		printf(" cs=%s ps=%s", NAME(attach, v[1]), NAME(attach, v[2]));
	for (unsigned int i = 0; i < n && 5 + i < l; i++)
		printf("%s%s", i ? "+" : (one_line ? ", " : " radio="), radio((int8_t)v[5 + i]));
	v = tlv_get(b, len, 0x12, &l);
	if (v && l >= 5) {
		unsigned int dl = v[4];

		printf("%s%03u-%02u", one_line ? ", " : " plmn=", v[0] | v[1] << 8, v[2] | v[3] << 8);
		if (dl && 5 + dl <= l) {
			printf(" ");
			for (unsigned int i = 0; i < dl; i++)
				putchar(v[5 + i] >= 0x20 && v[5 + i] < 0x7f ? v[5 + i] : '?');
		}
	}
	if (!one_line)
		putchar('\n');
}

static int cmd_nr_auto(void)
{
	struct svc nas;
	uint8_t r[4096], req[32], value[2];
	unsigned int l;
	const uint8_t *v;
	uint16_t pref;
	size_t o;
	int n;

	if (find_service(SVC_NAS, &nas)) {
		printf("nr5g_error=no NAS service\n");
		return 1;
	}
	n = qmi_req(&nas, 0x0034, NULL, 0, r, sizeof(r));
	if (n < 0) {
		print_failure("nr5g_preference", n);
		return 1;
	}
	v = tlv_get(r, n, 0x11, &l);
	if (!v || l < 2) {
		printf("nr5g_error=modem did not return a RAT preference\n");
		return 1;
	}
	pref = v[0] | v[1] << 8;
	if (pref & (1u << 6)) {
		printf("nr5g=already_allowed; no change\n");
		return 0;
	}
	pref |= 1u << 6;
	value[0] = pref;
	value[1] = pref >> 8;
	o = put_tlv(req, 0, 0x11, value, sizeof(value));
	/* QMI_NAS_CHANGE_DURATION_POWER_CYCLE: do not make a permanent change. */
	o = put_tlv(req, o, 0x17, (uint8_t[]){ 0 }, 1);
	n = qmi_req(&nas, 0x0033, req, o, r, sizeof(r));
	if (n < 0) {
		print_failure("nr5g_enable", n);
		return 1;
	}
	n = qmi_req(&nas, 0x0034, NULL, 0, r, sizeof(r));
	if (n < 0) {
		print_failure("nr5g_verify", n);
		return 1;
	}
	v = tlv_get(r, n, 0x11, &l);
	if (!v || l < 2 || !(v[0] & (1u << 6))) {
		printf("nr5g_error=modem did not retain NR in the current mode preference\n");
		return 1;
	}
	printf("nr5g=enabled_until_power_cycle (mode-mask 0x%04x)\n", v[0] | v[1] << 8);
	return 0;
}

/* NAS Get Signal Info: 0x14 LTE, 0x17 5G NR */
static void dec_signal(const uint8_t *b, int len, int one_line)
{
	unsigned int l;
	const uint8_t *v = tlv_get(b, len, 0x14, &l);

	if (v && l >= 6) {
		int rsrp = (int16_t)(v[2] | v[3] << 8), snr = (int16_t)(v[4] | v[5] << 8);

		if (one_line)
			printf(", RSRP %d dBm", rsrp);
		else
			printf("lte_signal=rssi %d dBm, rsrq %d dB, rsrp %d dBm, snr %.1f dB\n",
			       (int8_t)v[0], (int8_t)v[1], rsrp, snr / 10.0);
	}
	v = tlv_get(b, len, 0x17, &l);
	if (v && l >= 4) {
		int rsrp = (int16_t)(v[0] | v[1] << 8);
		int snr = (int16_t)(v[2] | v[3] << 8);

		if (one_line)
			printf(", NR RSRP %d dBm, NR SNR %.1f dB", rsrp, snr / 10.0);
		else
			printf("nr5g_signal=rsrp %d dBm, snr %.1f dB\n", rsrp, snr / 10.0);
	}
}

/* NAS Get System Selection Preference: the 5G NR mode bit is bit 6. */
static void dec_nr_preference(const uint8_t *b, int len, int one_line)
{
	unsigned int l;
	const uint8_t *v = tlv_get(b, len, 0x11, &l);

	printf("%snr5g_preference=", one_line ? ", " : "");
	if (!v || l < 2) {
		printf("unknown");
	} else {
		uint16_t pref = v[0] | v[1] << 8;

		printf("%s (mode-mask 0x%04x)", pref & (1u << 6) ? "allowed" : "not-allowed", pref);
	}
	if (!one_line)
		putchar('\n');
}

static void print_tlvs(const char *key, const uint8_t *b, int len)
{
	printf("%s=", key);
	for (int o = 0; o + 3 <= len;) {
		unsigned int t = b[o], l = b[o + 1] | b[o + 2] << 8;

		printf("%s%02x:", o ? " " : "", t);
		for (unsigned int i = 0; i < l && o + 3 + (int)i < len; i++)
			printf("%02x", b[o + 3 + i]);
		o += 3 + l;
	}
	putchar('\n');
}

/* ---- commands ---------------------------------------------------------- */

static int cmd_lookup(unsigned int service)
{
	struct svc list[128];
	int n = lookup(service, list, 128);

	for (int i = 0; i < n; i++)
		printf("%u %u %u %u %u\n", list[i].service, list[i].version,
		       list[i].instance, list[i].node, list[i].port);
	return n > 0 ? 0 : 1;
}

static void wda_format(const char *key, const uint8_t *tlv, size_t tlen)
{
	uint8_t r[2048];
	int n = ask(key, SVC_WDA, 0x0021, tlv, tlen, r, sizeof(r));

	if (n >= 0)
		print_tlvs(key, r, n);
}

static int cmd_info(void)
{
	static const uint8_t profile1[] = { 0x01, 0x02, 0x00, 0x00, 0x01 };	/* 3GPP, index 1 */
	/* endpoint: PCIe (3), interface 4, as the POCO F3 port binds it */
	static const uint8_t ep_pcie4[] = { 0x10, 0x08, 0x00, 3, 0, 0, 0, 4, 0, 0, 0 };
	uint8_t r[4096];
	unsigned int l;
	const uint8_t *v;
	int n;

	if ((n = ask("revision", SVC_DMS, 0x0023, NULL, 0, r, sizeof(r))) >= 0 &&
	    (v = tlv_get(r, n, 0x01, &l)))
		print_str("revision", v, l);
	if ((n = ask("mode", SVC_DMS, 0x002D, NULL, 0, r, sizeof(r))) >= 0)
		dec_mode(r, n);
	if ((n = ask("sim", SVC_UIM, 0x002F, NULL, 0, r, sizeof(r))) >= 0)
		dec_card(r, n);
	if ((n = ask("network", SVC_NAS, 0x0024, NULL, 0, r, sizeof(r))) >= 0)
		dec_serving(r, n, 0);
	n = ask("nr_preference", SVC_NAS, 0x0034, NULL, 0, r, sizeof(r));
	dec_nr_preference(n >= 0 ? r : NULL, n, 0);
	if ((n = ask("signal", SVC_NAS, 0x004F, NULL, 0, r, sizeof(r))) >= 0)
		dec_signal(r, n, 0);
	/* the stored APN: name only (TLV 0x14), never the credentials */
	if ((n = ask("apn", SVC_WDS, 0x002B, profile1, sizeof(profile1), r, sizeof(r))) >= 0 &&
	    (v = tlv_get(r, n, 0x14, &l)))
		print_str("apn", v, l);
	wda_format("data_format", NULL, 0);
	wda_format("data_format_pcie4", ep_pcie4, sizeof(ep_pcie4));
	return 0;
}

static int cmd_network(void)
{
	uint8_t r[4096];
	struct svc s;
	int n;

	if (find_service(SVC_NAS, &s)) {
		printf("no network service\n");
		return 1;
	}
	n = qmi_req(&s, 0x0024, NULL, 0, r, sizeof(r));
	if (n < 0) {
		print_failure("network", n);
		return 1;
	}
	dec_serving(r, n, 1);
	n = qmi_req(&s, 0x0034, NULL, 0, r, sizeof(r));
	dec_nr_preference(n >= 0 ? r : NULL, n, 1);
	n = qmi_req(&s, 0x004F, NULL, 0, r, sizeof(r));
	if (n >= 0)
		dec_signal(r, n, 1);
	putchar('\n');
	return 0;
}

static int cmd_online(void)
{
	static const uint8_t online[] = { 0x01, 0x01, 0x00, 0x00 };
	uint8_t r[256];
	int n = ask("online", SVC_DMS, 0x002E, online, sizeof(online), r, sizeof(r));

	if (n >= 0)
		printf("online=ok\n");
	return n < 0;
}

static int hexval(int c)
{
	return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 :
	       c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
}

static int cmd_raw(int argc, char **argv)
{
	uint8_t tlv[1024], r[8192];
	size_t tl = 0;
	unsigned int service = strtoul(argv[0], NULL, 0), msg = strtoul(argv[1], NULL, 0);
	int n;

	for (int i = 2; i < argc; i++) {
		char *colon = strchr(argv[i], ':');
		size_t start = tl;

		if (!colon || tl + 3 > sizeof(tlv))
			return 2;
		tlv[tl] = strtoul(argv[i], NULL, 16);
		tl += 3;
		for (const char *h = colon + 1; h[0] && h[1] && tl < sizeof(tlv); h += 2) {
			int a = hexval(h[0]), b = hexval(h[1]);

			if (a < 0 || b < 0)
				return 2;
			tlv[tl++] = a << 4 | b;
		}
		tlv[start + 1] = (tl - start - 3) & 0xff;
		tlv[start + 2] = (tl - start - 3) >> 8;
	}
	n = ask("raw", service, msg, tlv, tl, r, sizeof(r));
	if (n < 0)
		return 1;
	print_tlvs("reply", r, n);
	return 0;
}

static int cmd_dtr(const char *dev)
{
	int fd = open(dev, O_RDWR | O_CLOEXEC), bits = TIOCM_DTR | TIOCM_RTS;

	if (fd < 0 || ioctl(fd, TIOCMSET, &bits) < 0) {
		printf("dtr_error=%s\n", strerror(errno));
		return 1;
	}
	close(fd);
	printf("dtr=ok\n");
	return 0;
}

int usage(void)
{
	fprintf(stderr, "usage: mi10-qmi [-t MS] lookup [SERVICE] | info | network | online | nr-auto |\n"
		"       raw SERVICE MSG [TLV:HEX...] | dtr DEVICE |\n"
		"       connect [-a APN] [-u USER -p PASS [-A pap|chap|both]] [-e IFACE] [-m MUX] [-H HOOK]\n");
	return 2;
}

int main(int argc, char **argv)
{
	/* by hand: GNU getopt would reorder the subcommand's own options */
	argc--;
	argv++;
	if (argc >= 2 && !strcmp(argv[0], "-t")) {
		qmi_timeout_ms = atoi(argv[1]);
		argc -= 2;
		argv += 2;
	}
	if (argc < 1)
		return usage();
	if (!strcmp(argv[0], "dtr"))
		return argc == 2 ? cmd_dtr(argv[1]) : usage();
	if (open_sock())
		return 1;
	if (!strcmp(argv[0], "lookup"))
		return cmd_lookup(argc > 1 ? strtoul(argv[1], NULL, 0) : 0);
	if (!strcmp(argv[0], "info"))
		return cmd_info();
	if (!strcmp(argv[0], "network"))
		return cmd_network();
	if (!strcmp(argv[0], "online"))
		return cmd_online();
	if (!strcmp(argv[0], "nr-auto"))
		return cmd_nr_auto();
	if (!strcmp(argv[0], "connect"))
		return cmd_connect(argc, argv);
	if (!strcmp(argv[0], "raw") && argc >= 3)
		return cmd_raw(argc - 1, argv + 1);
	return usage();
}
