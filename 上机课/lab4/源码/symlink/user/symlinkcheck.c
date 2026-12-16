#include "kernel/types.h"
#include "kernel/stat.h"
#include "kernel/fcntl.h"
#include "user/user.h"

static void
check(int ok, char *what)
{
  if (!ok) {
    fprintf(2, "symlinkcheck: FAIL %s\n", what);
    exit(1);
  }
}

// Verify the inode type, exact length, and actual contents.
static uint
inspect(char *path, int flags, int type, char *expected)
{
  char buf[128];
  struct stat st;
  int fd = open(path, O_RDONLY | flags);
  check(fd >= 0 && fstat(fd, &st) == 0, path);
  check(st.type == type && st.size == strlen(expected), "type or length");
  check(read(fd, buf, sizeof(buf)) == st.size &&
        memcmp(buf, expected, st.size) == 0, "data");
  close(fd);
  return st.ino;
}

int
main(void)
{
  // Work in a new directory so no existing file can be overwritten.
  check(mkdir("sltest") == 0 && chdir("sltest") == 0, "mkdir");
  int fd = open("a.txt", O_CREATE | O_WRONLY);
  check(fd >= 0 && write(fd, "hello", 5) == 5, "create target");
  close(fd);
  uint ino = inspect("a.txt", 0, T_FILE, "hello");
  check(symlink("a.txt", "b.txt") == 0, "create link");
  check(symlink("wrong", "b.txt") == -1, "duplicate name");
  check(inspect("b.txt", 0, T_FILE, "hello") == ino, "target inode");
  printf("symlinkcheck: basic ok (hello, inode %u)\n", ino);

  uint linkino = inspect("b.txt", O_NOFOLLOW, T_SYMLINK, "a.txt");
  check(linkino != ino, "link inode");
  printf("symlinkcheck: nofollow ok (a.txt, inode %u)\n", linkino);

  check(symlink("b.txt", "c.txt") == 0, "chain");
  check(inspect("c.txt", 0, T_FILE, "hello") == ino, "chain inode");
  printf("symlinkcheck: chain ok (c.txt -> b.txt -> a.txt)\n");

  check(symlink("missing.txt", "d.txt") == 0, "dangling create");
  check(open("d.txt", O_RDONLY) == -1, "dangling open");
  inspect("d.txt", O_NOFOLLOW, T_SYMLINK, "missing.txt");
  printf("symlinkcheck: dangling ok (create=0, open=-1)\n");

  check(symlink("y", "x") == 0 && symlink("x", "y") == 0 &&
        symlink("self", "self") == 0, "cycle create");
  for (int i = 0; i < 20; i++)
    check(open("x", O_RDONLY) == -1 && open("self", O_RDONLY) == -1,
          "cycle open");
  printf("symlinkcheck: cycle ok (pair and self, open=-1)\n");

  check(chdir("..") == 0, "chdir");
  check(inspect("sltest/c.txt", 0, T_FILE, "hello") == ino, "relative");
  check(chdir("sltest") == 0, "return");
  check(symlink("/sltest/a.txt", "abs") == 0, "absolute create");
  check(inspect("abs", 0, T_FILE, "hello") == ino, "absolute");
  printf("symlinkcheck: relative and absolute paths ok\n");

  check(unlink("b.txt") == 0 && open("b.txt", O_NOFOLLOW) == -1 &&
        open("c.txt", O_RDONLY) == -1, "unlink link");
  check(inspect("a.txt", 0, T_FILE, "hello") == ino, "target survives");
  check(unlink("a.txt") == 0 && open("abs", O_RDONLY) == -1, "unlink target");
  inspect("abs", O_NOFOLLOW, T_SYMLINK, "/sltest/a.txt");
  printf("symlinkcheck: unlink ok (target survived)\n");
  check(unlink("abs") == 0 && unlink("c.txt") == 0 && unlink("d.txt") == 0 &&
        unlink("x") == 0 && unlink("y") == 0 && unlink("self") == 0 &&
        chdir("..") == 0 && unlink("sltest") == 0, "cleanup");
  printf("symlinkcheck: ALL TESTS PASSED\n");
  exit(0);
}
