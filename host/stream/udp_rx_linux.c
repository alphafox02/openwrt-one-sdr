/* SPDX-License-Identifier: MIT
 * ~78k datagrams/s at 40 Msps vrt8 would swamp per-packet recvfrom; recvmmsg
 * takes a burst per syscall.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <sys/socket.h>
#include <sys/uio.h>

#include "udp_rx_impl.h"

int udp_rx_recv(struct udp_rx *rx)
{
	struct mmsghdr msgs[UDP_RX_BATCH] = {0};
	struct iovec iov[UDP_RX_BATCH];
	for (int i = 0; i < UDP_RX_BATCH; i++) {
		iov[i].iov_base = rx->data[i];
		iov[i].iov_len = UDP_RX_BYTES;
		msgs[i].msg_hdr.msg_iov = &iov[i];
		msgs[i].msg_hdr.msg_iovlen = 1;
	}
	int got = recvmmsg(rx->fd, msgs, UDP_RX_BATCH, MSG_WAITFORONE, 0);
	if (got < 0) return errno == EAGAIN || errno == EINTR ? 0 : -1;
	for (int i = 0; i < got; i++) {
		rx->len[i] = msgs[i].msg_len;
		rx->truncated[i] = (msgs[i].msg_hdr.msg_flags & MSG_TRUNC) != 0;
	}
	return got;
}
