#include "kernel/types.h"
#include "kernel/fs.h"
#include "kernel/stat.h"
#include "kernel/fcntl.h"
#include "user/user.h"

static uint buf[BSIZE / sizeof(uint)];
static const char *path = "bigcheck.tmp";

static void
check(int ok, char *step, int block)
{
  if (!ok) {
    fprintf(2, "bigcheck: FAIL %s at block %d\n", step, block);
    exit(1);
  }
}

static uint
pattern(uint block, uint word)
{
  return block * 0x9e3779b1u ^ word * 0x85ebca6bu;
}

static void
run(int count, int pause_before_delete)
{
  struct stat st;
  check(stat(path, &st) < 0, "test file already exists", 0);
  int fd = open(path, O_CREATE | O_WRONLY);
  check(fd >= 0, "create", 0);
  for (int b = 0; b < count; b++) {
    for (int j = 0; j < BSIZE / sizeof(uint); j++)
      buf[j] = pattern(b, j);
    check(write(fd, buf, BSIZE) == BSIZE, "write", b);
  }
  if (count == MAXFILE)
    check(write(fd, buf, 1) == -1, "size limit", count);
  close(fd);

  fd = open(path, O_RDONLY);
  check(fd >= 0 && fstat(fd, &st) == 0 && st.size == count * BSIZE,
        "reopen/size", count);
  for (int b = 0; b < count; b++) {
    check(read(fd, buf, BSIZE) == BSIZE, "read", b);
    for (int j = 0; j < BSIZE / sizeof(uint); j++)
      check(buf[j] == pattern(b, j), "contents", b);
  }
  check(read(fd, buf, 1) == 0, "EOF", count);
  close(fd);
  if (pause_before_delete) {
    // Let the host examine the committed bitmap before unlink.
    char c;
    sync();
    printf("bigcheck: verified %d blocks, enter to unlink\n", count);
    check(read(0, &c, 1) == 1, "input", count);
  }
  check(unlink(path) == 0 && stat(path, &st) < 0, "unlink", count);
  printf("bigcheck: PASS %d blocks\n", count);
}

int
main(int argc, char **argv)
{
  if (argc == 1) {
    run(NDIRECT, 0);
    run(NDIRECT + 1, 0);
    run(3940, 0);
    exit(0);
  }
  int n = 0;
  if (argc > 3 || (argc == 3 && strcmp(argv[2], "pause") != 0))
    goto usage;
  for (char *s = argv[1]; *s; s++) {
    if (*s < '0' || *s > '9')
      goto usage;
    n = n * 10 + *s - '0';
    if (n > MAXFILE)
      goto usage;
  }
  if (n > 0) {
    run(n, argc == 3);
    exit(0);
  }
usage:
  fprintf(2, "usage: bigcheck [1..%d [pause]]\n", (int)MAXFILE);
  exit(1);
}
