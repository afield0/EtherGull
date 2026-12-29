// SPDX-License-Identifier: GPL-2.0-only
#pragma once
#include <stdint.h>
enum { WIDTH = 320, HEIGHT = 240, FRAME_BYTES = WIDTH * HEIGHT * 2 };
typedef struct { uint8_t data[FRAME_BYTES]; } Surface;
typedef void (*Region)(const Surface *, int x, int y, int w, int h);
void rect(Surface *, int x, int y, int w, int h, uint16_t color);
void text_at(Surface *, int x, int y, int scale, uint16_t color, const char *);
int text_width(const char *s, int scale);
void present_changes(Surface *last, const Surface *next, Region send);
