/* SPDX-License-Identifier: MIT
 * Batched UDP receive for the bridges. udp_rx.c is portable; the batching
 * itself is udp_rx_linux.c or udp_rx_darwin.c.
 */
#ifndef OWRT_UDP_RX_H
#define OWRT_UDP_RX_H
#include <stdint.h>

#define UDP_RX_BATCH 128
#define UDP_RX_BYTES 2048

#ifdef __cplusplus
extern "C" {
#endif

struct udp_rx;

/* Bind 0.0.0.0:port. NULL after printing why, including a refused buffer size. */
struct udp_rx *udp_rx_open(int port, int rcvbuf_bytes);
void udp_rx_close(struct udp_rx *rx);
/* Number of datagrams now held; 0 after 200 ms of silence; -1 on error. */
int udp_rx_recv(struct udp_rx *rx);
const uint8_t *udp_rx_data(const struct udp_rx *rx, int i);
unsigned udp_rx_len(const struct udp_rx *rx, int i);
int udp_rx_truncated(const struct udp_rx *rx, int i);

#ifdef __cplusplus
}
#endif
#endif
