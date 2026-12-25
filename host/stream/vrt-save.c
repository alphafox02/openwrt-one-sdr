/* SPDX-License-Identifier: MIT
 * Copyright 2026 CEMAXECUTER LLC.
 *
 * vrt-save — minimal VITA 49 (VRT) receiver for validation. Binds a UDP port and
 * writes interleaved int16 I,Q (host order) to a file for offline spectrum
 * analysis, whatever the wire format: Ci8 and packed 14-bit are scaled to the
 * same left-justified int16 range as Ci16. Exits 1 if the stream stops for 2 s
 * before SAMPLES complex samples have arrived.
 *
 *   vrt-save PORT OUTFILE SAMPLES
 */
#include <arpa/inet.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <sys/time.h>

#include "vrt-parse.h"

/* One packet's samples at a time, to keep up with 40 Msps. */
static void decode(const struct vrt_state *s, const uint8_t *p, size_t count, int16_t *iq)
{
	if (s->packed)
		for (size_t k = 0; k < 2 * count; k++)
			iq[k] = (int16_t)(vrt_get14(p, k * 14) * 4);
	else if (s->bits == 16)
		for (size_t k = 0; k < 2 * count; k++)
			iq[k] = (int16_t)(p[2 * k] << 8 | p[2 * k + 1]);
	else
		for (size_t k = 0; k < 2 * count; k++)
			iq[k] = (int16_t)((int8_t)p[k] * 256);
}

int main(int argc, char **argv)
{
	int port = argc > 1 ? atoi(argv[1]) : 4991;
	const char *outp = argc > 2 ? argv[2] : "vrt.ci16";
	long want = argc > 3 ? atol(argv[3]) : 2000000;   /* complex samples */
	int s = socket(AF_INET, SOCK_DGRAM, 0);
	struct sockaddr_in sa = { .sin_family = AF_INET, .sin_port = htons(port),
				  .sin_addr.s_addr = htonl(INADDR_ANY) };
	int rb = 16 << 20;
	if (setsockopt(s, SOL_SOCKET, SO_RCVBUF, &rb, sizeof(rb))) {
		perror("cannot get a 16 MiB receive buffer (on macOS raise kern.ipc.maxsockbuf)");
		return 1;
	}
	if (bind(s, (void *)&sa, sizeof(sa))) { perror("bind"); return 1; }
	FILE *f = fopen(outp, "wb");
	if (!f) { perror(outp); return 1; }

	static uint8_t d[65536];
	struct vrt_state state = {0};
	long got = 0;
	unsigned long pkts = 0, gaps = 0, bad = 0;
	while (got < want) {
		ssize_t n = recvfrom(s, d, sizeof(d), 0, 0, 0);
		if (n < 0) {
			if (errno == EINTR) continue;  /* Linux, resuming a stopped process */
			if (errno != EAGAIN && errno != EWOULDBLOCK) perror("recvfrom");
			break;
		}
		struct vrt_packet pkt;
		unsigned bits = state.bits;
		int kind = vrt_parse(d, (size_t)n, &state, &pkt);
		if (!kind) { bad++; continue; }
		if (kind == 1) {
			if (state.bits != bits)
				fprintf(stderr, "context: rf=%.0f Hz rate=%.0f Hz bits=%u\n",
					state.freq_fixed / 1048576.0, state.rate_fixed / 1048576.0, state.bits);
			gaps += pkt.boundary;
			continue;
		}
		if (!pkts++) {                     /* from here on, silence means the stream ended */
			struct timeval idle = { .tv_sec = 2 };
			setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &idle, sizeof(idle));
		}
		gaps += pkt.boundary;
		static int16_t iq[65536]; /* holds any datagram's samples, two values each */
		decode(&state, pkt.samples, pkt.count, iq);
		if (fwrite(iq, 2 * sizeof(*iq), pkt.count, f) != pkt.count) { perror(outp); return 1; }
		got += (long)pkt.count;
	}
	if (fclose(f)) { perror(outp); return 1; }
	fprintf(stderr, "saved %ld complex samples, %lu pkts, %lu seq gaps, %lu rejected, bits=%u\n",
		got, pkts, gaps, bad, state.bits);
	return got < want;
}
