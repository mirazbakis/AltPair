// iSH on the App Store (1.3.2) ends a program with "Bad system call" when it makes a
// system call iSH doesn't know, and clock_nanosleep is one. Rust's thread::sleep uses
// it, and so does tokio. iSH does have the older nanosleep, which waits just the same,
// so the i686 program waits with that.
//
// musl's own version is a weak symbol, so this one takes its place everywhere in the
// program. Its name is the one musl 1.2 gives clock_nanosleep on 32-bit processors.
//
// Waiting for another thread with a time limit has a like problem. Rust asks futex to
// wait until a moment (FUTEX_WAIT_BITSET), iSH only knows how to wait for a length
// (FUTEX_WAIT) and answers at once, and the program asks again as fast as it can. The
// `syscall` function here, in place of musl's, asks for the length instead.

use std::ffi::{c_int, c_long};

/// musl's timespec on i686, with 64-bit seconds.
#[repr(C)]
#[derive(Clone, Copy)]
struct Time {
    sec: i64,
    nsec: i32,
    _pad: i32,
}

/// The kernel's timespec for the older calls.
#[repr(C)]
#[derive(Default)]
struct Time32 {
    sec: i32,
    nsec: i32,
}

const CLOCK_GETTIME: c_long = 265;
const NANOSLEEP: c_long = 162;
/// Takes the kernel's older timespec, and its newer twin the one with 64-bit seconds.
const FUTEX: c_long = 240;
const FUTEX_TIME64: c_long = 422;
const PRIVATE: c_long = libc::FUTEX_PRIVATE_FLAG as c_long;
const WAIT_BITSET: c_long = libc::FUTEX_WAIT_BITSET as c_long;

// A system call with its arguments as they are. The result is below zero, down to
// -4095, for an error.
std::arch::global_asm!(
    ".globl altpair_system_call",
    "altpair_system_call:",
    "push ebp",
    "push ebx",
    "push esi",
    "push edi",
    "mov eax, [esp + 20]",
    "mov ebx, [esp + 24]",
    "mov ecx, [esp + 28]",
    "mov edx, [esp + 32]",
    "mov esi, [esp + 36]",
    "mov edi, [esp + 40]",
    "mov ebp, [esp + 44]",
    "int 0x80",
    "pop edi",
    "pop esi",
    "pop ebx",
    "pop ebp",
    "ret",
);

extern "C" {
    fn altpair_system_call(n: c_long, a: c_long, b: c_long, c: c_long, d: c_long, e: c_long, f: c_long) -> c_long;
}

/// musl's `syscall`, which takes any number of arguments. The ones a caller leaves out
/// are read from the stack and ignored by the call, as in musl's own.
#[no_mangle]
unsafe extern "C" fn syscall(n: c_long, a: c_long, b: c_long, c: c_long, d: c_long, e: c_long, f: c_long) -> c_long {
    let wait_until = (n == FUTEX || n == FUTEX_TIME64) && b == WAIT_BITSET | PRIVATE && f == -1;
    let result = if !wait_until {
        altpair_system_call(n, a, b, c, d, e, f)
    } else if d == 0 {
        altpair_system_call(FUTEX, a, libc::FUTEX_WAIT as c_long | PRIVATE, c, 0, 0, 0)
    } else {
        // The moment is on the monotonic clock.
        let then = if n == FUTEX {
            let t = &*(d as *const Time32);
            (t.sec.into(), t.nsec)
        } else {
            let t = &*(d as *const Time);
            (t.sec, t.nsec)
        };
        let mut now = Time32::default();
        altpair_system_call(CLOCK_GETTIME, libc::CLOCK_MONOTONIC as c_long, &mut now as *mut Time32 as c_long, 0, 0, 0, 0);
        match rest((now.sec.into(), now.nsec), then) {
            Some((sec, nsec)) => {
                let wait = Time32 { sec: sec.min(i32::MAX.into()) as i32, nsec };
                altpair_system_call(FUTEX, a, libc::FUTEX_WAIT as c_long | PRIVATE, c, &wait as *const Time32 as c_long, 0, 0)
            }
            None => -(libc::ETIMEDOUT as c_long),
        }
    };
    if (-4095..0).contains(&result) {
        *libc::__errno_location() = -result as c_int;
        return -1;
    }
    result
}

#[no_mangle]
unsafe extern "C" fn __clock_nanosleep_time64(clock: c_int, flags: c_int, wanted: *const Time, left: *mut Time) -> c_int {
    let wanted = *wanted;
    let until_then = flags & libc::TIMER_ABSTIME != 0;
    let (sec, nsec) = if until_then {
        let mut now = Time32::default();
        if libc::syscall(CLOCK_GETTIME, clock, &mut now as *mut Time32) != 0 {
            return *libc::__errno_location();
        }
        match rest((now.sec.into(), now.nsec), (wanted.sec, wanted.nsec)) {
            Some(rest) => rest,
            None => return 0,
        }
    } else {
        (wanted.sec, wanted.nsec)
    };
    let wait = Time32 { sec: sec.clamp(i32::MIN.into(), i32::MAX.into()) as i32, nsec };
    let mut remaining = Time32::default();
    if libc::syscall(NANOSLEEP, &wait as *const Time32, &mut remaining as *mut Time32) == 0 {
        return 0;
    }
    let error = *libc::__errno_location();
    if error == libc::EINTR && !until_then && !left.is_null() {
        *left = Time { sec: remaining.sec.into(), nsec: remaining.nsec, _pad: 0 };
    }
    error
}

/// Seconds and nanoseconds from `now` to `then`, or None when that has passed.
fn rest(now: (i64, i32), then: (i64, i32)) -> Option<(i64, i32)> {
    let (mut sec, mut nsec) = (then.0 - now.0, then.1 - now.1);
    if nsec < 0 {
        sec -= 1;
        nsec += 1_000_000_000;
    }
    (sec >= 0 && (sec, nsec) != (0, 0)).then_some((sec, nsec))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn counts_the_time_left() {
        assert_eq!(rest((10, 900_000_000), (12, 100_000_000)), Some((1, 200_000_000)));
        assert_eq!(rest((10, 5), (10, 5)), None);
        assert_eq!(rest((10, 5), (9, 9)), None);
    }

    #[test]
    fn sleeps() {
        let start = std::time::Instant::now();
        std::thread::sleep(std::time::Duration::from_millis(50));
        assert!(start.elapsed() >= std::time::Duration::from_millis(50));
    }
}
