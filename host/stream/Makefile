# SPDX-License-Identifier: MIT
# The two VITA 49 to shared-memory bridges. vita49-shm-flat needs FFTW3 (single precision).
CC ?= cc
CXX ?= c++
CFLAGS ?= -O2
CXXFLAGS ?= -O2
CPPFLAGS += -I include -I .

ifeq ($(shell uname -s),Darwin)
RX := udp_rx_darwin.o
FFTW_CFLAGS := $(shell pkg-config --cflags fftw3f)
FFTW_LIBS := $(shell pkg-config --libs fftw3f)
RT_LIBS :=
else
RX := udp_rx_linux.o
FFTW_CFLAGS :=
FFTW_LIBS := -lfftw3f
RT_LIBS := -lrt
endif

.PHONY: all clean
all: vita49-shm vita49-shm-flat

vita49-shm: vita49-shm.o udp_rx.o $(RX)
	$(CC) $(LDFLAGS) $^ $(RT_LIBS) -o $@

vita49-shm-flat: vita49-shm-flat.o flatten.o udp_rx.o $(RX)
	$(CXX) $(LDFLAGS) $^ $(FFTW_LIBS) $(RT_LIBS) -o $@

%.o: %.c udp_rx.h udp_rx_impl.h vrt-parse.h include/w1700k_stream.h
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

%.o: %.cpp udp_rx.h flatten.h vrt-parse.h include/w1700k_stream.h
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $(FFTW_CFLAGS) -c $< -o $@

clean:
	rm -f *.o vita49-shm vita49-shm-flat
