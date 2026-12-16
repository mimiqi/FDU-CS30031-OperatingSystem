#include "kernel/types.h"
#include "kernel/fsinfo.h"
#include "kernel/stat.h"
#include "kernel/fcntl.h"
#include "user/user.h"

static void
check(int ok, char *what)
{
  if (!ok) {
    fprintf(2, "fsinfo: FAIL %s\n", what);
    exit(1);
  }
}

static struct fsinfo
query(void)
{
  struct fsinfo f;
  check(fsinfo(&f) == 0, "system call");
  check(f.total_blocks && f.free_blocks <= f.total_blocks &&
        f.total_inodes && f.free_inodes < f.total_inodes, "range");
  return f;
}

int
main(int argc, char **argv)
{
  struct fsinfo start = query();
  if (argc == 1) {
    printf("Total data blocks: %u\n", start.total_blocks);
    printf("Free data blocks: %u\n", start.free_blocks);
    printf("Total usable inodes: %u\n", start.total_inodes);
    printf("Free inodes: %u\n", start.free_inodes);
    exit(0);
  }
  if (argc != 2 || strcmp(argv[1], "test")) {
    fprintf(2, "usage: fsinfo [test]\n");
    exit(1);
  }
  struct stat st;
  char *path = "fsinfo.tmp";
  check(fsinfo((struct fsinfo *)-1) == -1, "invalid address");
  check(stat(path, &st) < 0, "test file already exists");
  int fd = open(path, O_CREATE | O_RDWR);
  check(fd >= 0, "create");
  struct fsinfo empty = query();
  check(empty.free_inodes + 1 == start.free_inodes, "inode allocation");
  check(write(fd, "hello", 5) == 5, "write");
  struct fsinfo full = query();
  check(full.free_blocks + 1 == empty.free_blocks, "block allocation");
  check(unlink(path) == 0, "unlink");
  struct fsinfo held = query();
  check(memcmp(&full, &held, sizeof(full)) == 0, "open inode lifetime");
  close(fd);
  struct fsinfo end = query();
  check(end.free_inodes == start.free_inodes && end.free_blocks == empty.free_blocks &&
        end.total_inodes == start.total_inodes && end.total_blocks == start.total_blocks,
        "release on last close");
  printf("fsinfo: PASS invalid pointer, allocation, unlink, last close\n");
  exit(0);
}
