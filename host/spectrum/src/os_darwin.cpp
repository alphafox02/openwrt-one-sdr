// SPDX-License-Identifier: MIT
// macOS has no accept4 or pipe2, so close-on-exec is set just after creation.
// A fork on another thread in between would pass that descriptor to the
// controller child, which does not use it.
#include "os.h"

#include <cerrno>
#include <ctime>
#include <stdexcept>

#include <fcntl.h>
#include <sys/event.h>
#include <unistd.h>

namespace {

void change(int queue, uintptr_t ident, int16_t filter, uint16_t flags, uint32_t fflags, uint64_t key)
{
    struct kevent event;
    EV_SET(&event, ident, filter, flags, fflags, 0, reinterpret_cast<void *>(uintptr_t(key)));
    // Deleting a filter that was never added is the one expected failure.
    if (kevent(queue, &event, 1, nullptr, 0, nullptr) && !((flags & EV_DELETE) && errno == ENOENT))
        throw std::runtime_error("kevent failed");
}

int close_on_exec(int fd)
{
    if (fd >= 0) fcntl(fd, F_SETFD, FD_CLOEXEC);
    return fd;
}

}  // namespace

Poller::Poller() : fd_(close_on_exec(kqueue()))
{
    if (fd_ < 0) throw std::runtime_error("cannot create the event loop");
    change(fd_, 0, EVFILT_USER, EV_ADD | EV_CLEAR, 0, kWake);
}

Poller::~Poller() { close(fd_); }

void Poller::add(int fd, uint64_t key) { change(fd_, uintptr_t(fd), EVFILT_READ, EV_ADD, 0, key); }

void Poller::want_write(int fd, uint64_t key, bool on)
{
    change(fd_, uintptr_t(fd), EVFILT_WRITE, on ? EV_ADD : EV_DELETE, 0, key);
}

void Poller::remove(int fd)
{
    change(fd_, uintptr_t(fd), EVFILT_READ, EV_DELETE, 0, 0);
    change(fd_, uintptr_t(fd), EVFILT_WRITE, EV_DELETE, 0, 0);
}

void Poller::wake() { change(fd_, 0, EVFILT_USER, 0, NOTE_TRIGGER, kWake); }

int Poller::wait(Event *out, int capacity, int timeout_ms)
{
    struct kevent events[64];
    timespec timeout{timeout_ms / 1000, long(timeout_ms % 1000) * 1000000};
    int n = kevent(fd_, nullptr, 0, events, capacity < 64 ? capacity : 64, &timeout);
    if (n < 0) {
        if (errno == EINTR) return 0;
        throw std::runtime_error("kevent failed");
    }
    for (int i = 0; i < n; ++i) {
        // An end of stream on the read side is "readable": read() then reports it.
        out[i] = {uint64_t(reinterpret_cast<uintptr_t>(events[i].udata)), events[i].filter == EVFILT_READ,
                  events[i].filter == EVFILT_WRITE, (events[i].flags & EV_ERROR) != 0};
    }
    return n;
}

int open_socket(int family, int type, int protocol) { return close_on_exec(socket(family, type, protocol)); }

int accept_client(int listener, sockaddr *address, socklen_t *length)
{
    int fd = close_on_exec(accept(listener, address, length));
    if (fd >= 0) fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
    return fd;
}

int cloexec_pipe(int fds[2])
{
    if (pipe(fds)) return -1;
    close_on_exec(fds[0]);
    close_on_exec(fds[1]);
    return 0;
}
