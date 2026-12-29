// SPDX-License-Identifier: GPL-2.0-only
#include "pattern.h"
#include <stddef.h>

enum { WHITE = 0xffff, BLACK = 0 };
static const uint16_t bars[] = {
    WHITE, 0xffe0, 0x07ff, 0x07e0, 0xf81f, 0xf800, 0x001f, BLACK
};

// Store the high byte first, exactly as the panel receives it.
static void pixel(uint8_t *frame, int x, int y, uint16_t color)
{
    size_t i = 2 * (y * WIDTH + x);
    frame[i] = color >> 8;
    frame[i+1] = color & 255;
}

static void label(uint8_t *frame, int x, int y, int bottom, int right)
{
    static const uint8_t glyphs[][7] = {
        {31, 4, 4, 4, 4, 4, 4},       // T
        {30, 17, 17, 30, 17, 17, 30}, // B
        {16, 16, 16, 16, 16, 16, 31}, // L
        {30, 17, 17, 30, 20, 18, 17}, // R
    };
    for (int j = -4; j < 25; ++j) {
        for (int i = -4; i < 37; ++i) {
            int col = i % 18;
            int glyph = i < 18 ? bottom : 2 + right;
            int ink = j >= 0 && j < 21 && i >= 0 && i < 33 && col < 15 &&
                (glyphs[glyph][j / 3] & (16 >> (col / 3)));
            pixel(frame, x+i, y+j, ink ? WHITE : BLACK);
        }
    }
}

void draw_pattern(uint8_t frame[FRAME_BYTES])
{
    for (int y = 0; y < HEIGHT; ++y) {
        for (int x = 0; x < WIDTH; ++x) {
            uint16_t color = bars[x * 8 / WIDTH];
            if (y >= HEIGHT-68 && y < HEIGHT-44) {
                unsigned v = x * 31 / (WIDTH-1);
                color = (v << 11) | ((v * 63 / 31) << 5) | v;
            }
            if (x < 2 || x >= WIDTH-2 || y < 2 || y >= HEIGHT-2)
                color = BLACK;
            if (!x || !y || x == WIDTH-1 || y == HEIGHT-1)
                color = WHITE;
            pixel(frame, x, y, color);
        }
    }
    for (int i = 0; i < 4; ++i)
        label(frame, i & 1 ? WIDTH-43 : 10, i & 2 ? HEIGHT-31 : 10,
              i >> 1, i & 1);
}
