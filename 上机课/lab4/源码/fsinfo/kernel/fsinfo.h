#ifndef XV6_FSINFO_H
#define XV6_FSINFO_H

struct fsinfo {
  uint total_blocks;
  uint free_blocks;
  uint total_inodes;
  uint free_inodes;
};

#endif
