// SPDX-License-Identifier: GPL-2.0-only
#include "graphics.h"
#include <string.h>

// Original 5x7 glyphs, stored as rows from the top down.
static const uint8_t font[128][7] = {
    ['0']={14,17,17,17,17,17,14}, ['1']={4,12,4,4,4,4,14},
    ['2']={14,17,1,2,4,8,31}, ['3']={30,1,1,14,1,1,30},
    ['4']={2,6,10,18,31,2,2}, ['5']={31,16,16,30,1,1,30},
    ['6']={14,16,16,30,17,17,14}, ['7']={31,1,2,4,8,8,8},
    ['8']={14,17,17,14,17,17,14}, ['9']={14,17,17,15,1,1,14},
    ['A']={14,17,17,31,17,17,17}, ['B']={30,17,17,30,17,17,30},
    ['C']={15,16,16,16,16,16,15}, ['D']={30,17,17,17,17,17,30},
    ['E']={31,16,16,30,16,16,31}, ['F']={31,16,16,30,16,16,16},
    ['G']={15,16,16,23,17,17,15}, ['H']={17,17,17,31,17,17,17},
    ['I']={14,4,4,4,4,4,14}, ['J']={7,2,2,2,2,18,12},
    ['K']={17,18,20,24,20,18,17}, ['L']={16,16,16,16,16,16,31},
    ['M']={17,27,21,21,17,17,17}, ['N']={17,25,25,21,19,19,17},
    ['O']={14,17,17,17,17,17,14}, ['P']={30,17,17,30,16,16,16},
    ['Q']={14,17,17,17,21,18,13}, ['R']={30,17,17,30,20,18,17},
    ['S']={15,16,16,14,1,1,30}, ['T']={31,4,4,4,4,4,4},
    ['U']={17,17,17,17,17,17,14}, ['V']={17,17,17,17,17,10,4},
    ['W']={17,17,17,21,21,21,10}, ['X']={17,17,10,4,10,17,17},
    ['Y']={17,17,10,4,4,4,4}, ['Z']={31,1,2,4,8,16,31},
    ['b']={16,16,30,17,17,17,30}, ['p']={0,30,17,17,30,16,16},
    ['s']={0,0,15,16,14,1,30}, ['-']={0,0,0,14,0,0,0},
    ['.']={0,0,0,0,0,6,6}, [':']={0,4,4,0,4,4,0}, ['/']={1,1,2,4,8,16,16},
    ['_']={0,0,0,0,0,0,31}, ['(']={2,4,8,8,8,4,2}, [')']={8,4,2,2,2,4,8},
    ['+']={0,4,4,31,4,4,0}, ['?']={14,17,1,2,4,0,4},
};

void rect(Surface *s, int x, int y, int w, int h, uint16_t color)
{
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (w <= 0 || h <= 0 || x >= WIDTH || y >= HEIGHT) return;
    if (w > WIDTH-x) w = WIDTH-x;
    if (h > HEIGHT-y) h = HEIGHT-y;
    for (int row = y; row < y+h; ++row) {
        uint8_t *p = &s->data[2*(row*WIDTH+x)];
        for (int i = 0; i < w; ++i) {
            *p++ = color >> 8;
            *p++ = color & 255;
        }
    }
}

int text_width(const char *s, int scale)
{
    return *s ? ((int)strlen(s)*6-1)*scale : 0;
}

void text_at(Surface *s, int x, int y, int scale, uint16_t color, const char *str)
{
    for (; *str; ++str, x += 6*scale) {
        unsigned c = (unsigned char)*str;
        if (c >= 128) c = '?';
        for (int j = 0; j < 7; ++j)
            for (int i = 0; i < 5; ++i)
                if (font[c][j] & (16 >> i))
                    rect(s, x+i*scale, y+j*scale, scale, scale, color);
    }
}

// Compare small horizontal strips. Skip unchanged pixels and merge adjacent tiles.
void present_changes(Surface *last, const Surface *next, Region send)
{
    enum { TILE = 8 };
    _Static_assert(WIDTH % TILE == 0 && HEIGHT % TILE == 0, "whole tiles");
    for (int y = 0; y < HEIGHT; y += TILE) {
        int start = -1;
        for (int x = 0; x <= WIDTH; x += TILE) {
            int changed = 0;
            for (int i = 0; x < WIDTH && i < TILE; ++i) {
                int p = 2*((y+i)*WIDTH+x);
                if (memcmp(last->data+p, next->data+p, 2*TILE)) {
                    changed = 1;
                    break;
                }
            }
            if (changed && start < 0) start = x;
            if (!changed && start >= 0) {
                send(next, start, y, x-start, TILE);
                for (int i = 0; i < TILE; ++i) {
                    int p = 2*((y+i)*WIDTH+start);
                    memcpy(last->data+p, next->data+p, 2*(x-start));
                }
                start = -1;
            }
        }
    }
}
