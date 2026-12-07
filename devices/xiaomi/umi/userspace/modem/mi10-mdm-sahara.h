// SPDX-License-Identifier: GPL-2.0
#ifndef MI10_MDM_SAHARA_H
#define MI10_MDM_SAHARA_H

void logmsg(int to_kmsg, const char *fmt, ...) __attribute__((format(printf, 2, 3)));
#define info(...) logmsg(1, __VA_ARGS__)
#define dbg(...) logmsg(0, __VA_ARGS__)

int load_map(const char *file);
void reset_images(void);
int sahara_images(int fd);
void efs_serve(int fd, const char *efs_dir);

#endif
