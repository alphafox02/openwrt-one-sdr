// SPDX-License-Identifier: MIT
#include "os.h"

#include <cerrno>
#include <stdexcept>

#include <fcntl.h>
#include <sys/epoll.h>
#include <sys/eventfd.h>
#include <unistd.h>

namespace {

void control(int epoll, int op, int fd, uint64_t key, uint32_t events)
{
    epoll_event ev{};
    ev.events = events;
    ev.data.u64 = key;
    if (epoll_ctl(epoll, op, fd, &ev)) throw std::runtime_error("epoll_ctl failed");
}

}  // namespace

Poller::Poller() : fd_(epoll_create1(EPOLL_CLOEXEC)), wake_fd_(eventfd(0, EFD_NONBLOCK | EFD_CLOEXEC))
{
    if (fd_ < 0 || wake_fd_ < 0) throw std::runtime_error("cannot create the event loop");
    control(fd_, EPOLL_CTL_ADD, wake_fd_, kWake, EPOLLIN);
}

Poller::~Poller()
{
    close(wake_fd_);
    close(fd_);
}

void Poller::add(int fd, uint64_t key) { control(fd_, EPOLL_CTL_ADD, fd, key, EPOLLIN | EPOLLRDHUP); }

void Poller::want_write(int fd, uint64_t key, bool on)
{
    control(fd_, EPOLL_CTL_MOD, fd, key, EPOLLIN | EPOLLRDHUP | (on ? uint32_t(EPOLLOUT) : 0u));
}

void Poller::remove(int fd) { control(fd_, EPOLL_CTL_DEL, fd, 0, 0); }

void Poller::wake()
{
    uint64_t one = 1;
    if (write(wake_fd_, &one, sizeof(one)) < 0) {
        // The counter is saturated only if nobody reads it; nothing to do.
    }
}

int Poller::wait(Event *out, int capacity, int timeout_ms)
{
    epoll_event events[64];
    int n = epoll_wait(fd_, events, capacity < 64 ? capacity : 64, timeout_ms);
    if (n < 0) {
        if (errno == EINTR) return 0;
        throw std::runtime_error("epoll failed");
    }
    for (int i = 0; i < n; ++i) {
        uint64_t key = events[i].data.u64;
        if (key == kWake) {
            uint64_t count;
            while (read(wake_fd_, &count, sizeof(count)) > 0) {
            }
        }
        out[i] = {key, (events[i].events & EPOLLIN) != 0, (events[i].events & EPOLLOUT) != 0,
                  (events[i].events & (EPOLLERR | EPOLLHUP)) != 0};
    }
    return n;
}

int open_socket(int family, int type, int protocol) { return socket(family, type | SOCK_CLOEXEC, protocol); }

int accept_client(int listener, sockaddr *address, socklen_t *length)
{
    return accept4(listener, address, length, SOCK_NONBLOCK | SOCK_CLOEXEC);
}

int cloexec_pipe(int fds[2]) { return pipe2(fds, O_CLOEXEC); }
