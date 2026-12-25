/* SPDX-License-Identifier: MIT
 * macOS has no recvmmsg: wait for one datagram, then take what is already queued.
 */
#include <errno.h>
#include <sys/socket.h>
#include <sys/uio.h>

#include "udp_rx_impl.h"

int udp_rx_recv(struct udp_rx *rx)
{
	int n = 0;
	while (n < UDP_RX_BATCH) {
		struct iovec iov = { .iov_base = rx->data[n], .iov_len = UDP_RX_BYTES };
		struct msghdr msg = { .msg_iov = &iov, .msg_iovlen = 1 };
		ssize_t got = recvmsg(rx->fd, &msg, n ? MSG_DONTWAIT : 0);
		if (got < 0)
			return n || errno == EAGAIN || errno == EINTR ? n : -1;
		rx->len[n] = (unsigned)got;
		rx->truncated[n] = (msg.msg_flags & MSG_TRUNC) != 0;
		n++;
	}
	return n;
}
