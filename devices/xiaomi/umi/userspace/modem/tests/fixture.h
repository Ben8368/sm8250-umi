// SPDX-License-Identifier: BSD-3-Clause
#ifndef MODEM_TEST_FIXTURE_H
#define MODEM_TEST_FIXTURE_H

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CHECK(expr) do { \
	if (!(expr)) { \
		fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #expr); \
		exit(EXIT_FAILURE); \
	} \
} while (0)

#define RUN(test) do { \
	test(); \
	printf("PASS %s\n", #test); \
} while (0)

#endif
