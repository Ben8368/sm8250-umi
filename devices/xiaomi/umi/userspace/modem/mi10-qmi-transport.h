// SPDX-License-Identifier: GPL-2.0
#ifndef MI10_QMI_TRANSPORT_H
#define MI10_QMI_TRANSPORT_H

#include <signal.h>
#include <stddef.h>
#include <stdint.h>

enum { QRTR_BYE = 3, QRTR_NEW_SERVER = 4, QRTR_DEL_SERVER = 5, QRTR_NEW_LOOKUP = 10 };

struct ctrl_pkt {
	uint32_t cmd;
	uint32_t service, instance, node, port;
};

enum { SVC_WDS = 1, SVC_DMS = 2, SVC_NAS = 3, SVC_UIM = 11, SVC_WDA = 0x1a, SVC_DPM = 0x2f };

struct svc {
	unsigned int service, version, instance, node, port;
};


/* Shared by synchronous requests and the data-session indication loop. */
extern int qmi_sock;
extern int qmi_timeout_ms;
extern unsigned int qmi_last_error;
extern int qmi_last_len; /* TLV bytes in the last reply, also on errors */
extern volatile sig_atomic_t qmi_stopping;

int open_sock(void);
int lookup(unsigned int service, struct svc *out, int max);
int find_service(unsigned int service, struct svc *s);
int qmi_req(const struct svc *s, uint16_t msg, const uint8_t *tlv, size_t tlen,
            uint8_t *resp, size_t rmax);
const uint8_t *tlv_get(const uint8_t *b, int len, unsigned int type, unsigned int *tl);
size_t put_tlv(uint8_t *b, size_t o, unsigned int t, const void *v, size_t l);

#endif
