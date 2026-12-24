// SPDX-License-Identifier: MIT
// The system calls that differ between Linux (os_linux.cpp) and macOS
// (os_darwin.cpp): the event loop, and close-on-exec descriptors.
// Written for openwrt-one-sdr; not part of the vendored viewer.
#pragma once

#include <cstdint>
#include <sys/socket.h>

// Level-triggered readiness, one 64-bit key per descriptor.
class Poller {
public:
    struct Event {
        uint64_t key;
        bool readable, writable, failed;
    };
    static constexpr uint64_t kWake = ~0ull;

    Poller();
    ~Poller();
    Poller(const Poller &) = delete;
    Poller &operator=(const Poller &) = delete;

    void add(int fd, uint64_t key);  // read interest
    void want_write(int fd, uint64_t key, bool on);
    void remove(int fd);             // before closing fd
    void wake();                     // any thread
    // Events ready within timeout_ms. A wake() arrives already consumed, as key kWake.
    int wait(Event *out, int capacity, int timeout_ms);

private:
    int fd_ = -1;
#ifdef __linux__
    int wake_fd_ = -1;  // kqueue needs no descriptor for waking
#endif
};

int open_socket(int family, int type, int protocol);                        // close-on-exec
int accept_client(int listener, sockaddr *address, socklen_t *length);      // nonblocking, close-on-exec
int cloexec_pipe(int fds[2]);                                               // like pipe()
