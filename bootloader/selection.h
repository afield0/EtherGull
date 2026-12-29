// SPDX-License-Identifier: GPL-2.0-only
#pragma once
typedef unsigned int word;
typedef unsigned char byte;
enum { LEB = 126976, BLOCKS = 80, CAPACITY = LEB * BLOCKS, SD_DEV = 1, INSTALLED = 2 };
int sd_override(byte *dest);
int nand_bundle(byte *dest);
int read_ubi(byte *dest, int (*page)(word, byte *));
int select_kernel(byte *scratch, byte *tree, byte *kernel);
typedef int (*read_page)(word, byte *);
int scan_ubi(unsigned short *map, byte *buf, read_page page, word first, word end);
int audit_ubi(byte *dest, read_page page);
word ubi_crc(const byte *, word);
word android_length(const byte *);
int android_unpack(const byte *, word, byte *, byte *);
void copy_image(byte *dest, const byte *src, word size);
