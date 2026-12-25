/* SPDX-License-Identifier: MIT */
#include <arpa/inet.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#include "udp_rx_impl.h"

struct udp_rx *udp_rx_open(int port, int rcvbuf_bytes)
{
	struct udp_rx *rx = calloc(1, sizeof(*rx));
	if (!rx) { perror("udp_rx"); return NULL; }
	rx->fd = socket(AF_INET, SOCK_DGRAM, 0);
	struct sockaddr_in sa = { .sin_family = AF_INET, .sin_port = htons(port),
				  .sin_addr.s_addr = htonl(INADDR_ANY) };
	struct timeval idle = { .tv_usec = 200000 };
	if (rx->fd < 0) {
		perror("socket");
	} else if (setsockopt(rx->fd, SOL_SOCKET, SO_RCVBUF, &rcvbuf_bytes, sizeof(rcvbuf_bytes))) {
		perror("cannot set the receive buffer (on macOS raise kern.ipc.maxsockbuf)");
	} else if (setsockopt(rx->fd, SOL_SOCKET, SO_RCVTIMEO, &idle, sizeof(idle))) {
		perror("SO_RCVTIMEO");
	} else if (bind(rx->fd, (void *)&sa, sizeof(sa))) {
		perror("bind");
	} else {
		return rx;
	}
	udp_rx_close(rx);
	return NULL;
}

void udp_rx_close(struct udp_rx *rx)
{
	if (rx->fd >= 0) close(rx->fd);
	free(rx);
}

const uint8_t *udp_rx_data(const struct udp_rx *rx, int i) { return rx->data[i]; }
unsigned udp_rx_len(const struct udp_rx *rx, int i) { return rx->len[i]; }
int udp_rx_truncated(const struct udp_rx *rx, int i) { return rx->truncated[i]; }
