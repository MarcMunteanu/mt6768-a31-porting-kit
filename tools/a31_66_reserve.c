// SPDX-License-Identifier: GPL-2.0
/*
 * Reserve a fixed place for the 6.6 test system inside the real /data (f2fs), from Android or TWRP on 4.14.
 *
 *   a31_66_reserve create FILE GIB   make a pinned file that f2fs does not move
 *   a31_66_reserve show FILE         check it and print its place in sectors, relative to the partition
 *
 * No C library, so it runs in TWRP and in Android:
 *   clang --target=aarch64-linux-gnu -O2 -ffreestanding -nostdlib -static -fuse-ld=lld -Wall -Werror -o a31_66_reserve a31_66_reserve.c
 */
typedef unsigned long long u64;
typedef unsigned int u32;

#define AT_FDCWD		-100
#define O_RDWR			2
#define O_CREAT			0100
#define O_EXCL			0200
#define SET_PIN_FILE		0x4004f50dUL
#define GET_PIN_FILE		0x8004f50eUL
#define GETFLAGS		0x80086601UL
#define FIEMAP			0xc020660bUL
#define ENCRYPTED		0x800
#define COMPRESSED		0x4
#define EXTENTS			4096
/* Anything but "last" and "merged" means that the place is not final or not plain. "unwritten" is normal for a new file. */
#define EXTENT_LAST		0x1
#define EXTENT_BAD		0x20e	/* unknown, delayed, encoded, inline */
#define EXTENT_CRYPT		0x80
/* f2fs reports blocks that have no place yet at this address. Such a file was formatted or punched. */
#define NO_PLACE		(0xfffffff0ULL * 4096)

struct extent { u64 logical, physical, length, r1[2]; u32 flags, r2[3]; };
static struct { u64 start, length; u32 flags, mapped, count, r; struct extent e[EXTENTS]; } map;

static long call(long n, long a, long b, long c, long d)
{
	register long x8 __asm__("x8") = n, x0 __asm__("x0") = a, x1 __asm__("x1") = b;
	register long x2 __asm__("x2") = c, x3 __asm__("x3") = d;

	__asm__ volatile("svc 0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2), "r"(x3) : "memory", "cc");
	return x0;
}

void *memset(void *p, int c, unsigned long n)
{
	volatile char *q = p;

	while (n--)
		*q++ = c;
	return p;
}

static void text(const char *s)
{
	long n = 0;

	while (s[n])
		n++;
	call(64, 1, (long)s, n, 0);
}

static void number(u64 v)
{
	char b[21];
	int i = 20;

	b[i] = 0;
	do
		b[--i] = '0' + v % 10;
	while (v /= 10);
	text(b + i);
}

static __attribute__((noreturn)) void stop(const char *what, long error)
{
	text("FAILED: ");
	text(what);
	if (error) {
		text(", error ");
		number(-error);
	}
	text("\n");
	for (;;)
		call(93, 1, 0, 0, 0);
}

static int same(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return *a == *b;
}

static void show(long fd)
{
	u64 next = 0, size = call(62, fd, 0, 2, 0);
	u32 pinned = 0, i;
	long flags = 0, ret;

	ret = call(29, fd, GET_PIN_FILE, (long)&pinned, 0);
	if (ret < 0)
		stop("cannot read the pin", ret);
	/* This is the number of failed moves. f2fs drops the pin after many of them, so the place must be checked again before each use. */
	ret = call(29, fd, GETFLAGS, (long)&flags, 0);
	if (ret < 0 || flags & (ENCRYPTED | COMPRESSED))
		stop("the file is encrypted or compressed", ret);
	map.length = ~0ULL;
	map.flags = 1;	/* sync */
	map.count = EXTENTS;
	ret = call(29, fd, FIEMAP, (long)&map, 0);
	if (ret < 0)
		stop("no extent map", ret);
	if (!map.mapped || !(map.e[map.mapped - 1].flags & EXTENT_LAST))
		stop("too many pieces", 0);
	text("gc-failures "); number(pinned); text("\nbytes "); number(size); text("\nplace ");
	for (i = 0; i < map.mapped; i++) {
		struct extent *e = &map.e[i];
		u64 start = e->physical, length = e->length;

		if (e->logical != next || e->flags & (EXTENT_BAD | EXTENT_CRYPT) || start % 4096 || length % 4096 ||
		    start >= NO_PLACE)
			stop("a piece is not usable", 0);
		/* Join neighbours. */
		while (i + 1 < map.mapped && map.e[i + 1].physical == start + length &&
		       map.e[i + 1].logical == e->logical + length && !(map.e[i + 1].flags & (EXTENT_BAD | EXTENT_CRYPT)))
			length += map.e[++i].length;
		next = e->logical + length;
		if (e != map.e)
			text(",");
		number(start / 512); text("+"); number(length / 512);
	}
	text("\n");
	if (next != size)
		stop("the file has a hole", 0);
}

__attribute__((used)) static void run(long *sp)
{
	long argc = sp[0], fd, ret;
	char **argv = (char **)(sp + 1);
	u32 pin = 1;
	u64 gib = 0;

	if (argc == 3 && same(argv[1], "show")) {
		fd = call(56, AT_FDCWD, (long)argv[2], 0, 0);
		if (fd < 0)
			stop("cannot open the file", fd);
		show(fd);
	} else if (argc == 4 && same(argv[1], "create")) {
		for (char *p = argv[3]; *p >= '0' && *p <= '9'; p++)
			gib = gib * 10 + *p - '0';
		if (gib < 1 || gib > 64)
			stop("size must be 1 to 64 GiB", 0);
		fd = call(56, AT_FDCWD, (long)argv[2], O_RDWR | O_CREAT | O_EXCL, 0600);
		if (fd < 0)
			stop("cannot create the file", fd);
		ret = call(29, fd, SET_PIN_FILE, (long)&pin, 0);
		if (ret < 0)
			stop("cannot pin the file", ret);
		ret = call(47, fd, 0, 0, gib << 30);
		if (ret < 0)
			stop("cannot reserve the space", ret);
		ret = call(82, fd, 0, 0, 0);
		if (ret < 0)
			stop("cannot save the file", ret);
		show(fd);
	} else {
		stop("use: create FILE GIB, or show FILE", 0);
	}
	for (;;)
		call(93, 0, 0, 0, 0);
}

__asm__(".globl _start\n_start:\n\tmov x0, sp\n\tb run\n");
