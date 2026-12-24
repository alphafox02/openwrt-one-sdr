/* SPDX-License-Identifier: MIT
 * What udp_rx.c and the per-platform receive files share.
 */
#ifndef OWRT_UDP_RX_IMPL_H
#define OWRT_UDP_RX_IMPL_H
#include "udp_rx.h"

struct udp_rx {
	int fd;
	uint8_t data[UDP_RX_BATCH][UDP_RX_BYTES];
	unsigned len[UDP_RX_BATCH];
	uint8_t truncated[UDP_RX_BATCH];
};
#endif
