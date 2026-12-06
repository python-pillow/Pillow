/*
 * Verified branchless sliding-window median networks for 3x3, 5x5, and 7x7
 * MedianFilter.
 *
 * Each row's horizontal K-pixel runs are presorted once in an L1-resident tile
 * ring buffer, then pairs of adjacent output rows share the K-1 overlapping
 * sorted runs through a verified core network before branching into read-once
 * merge-median tails:
 *   3x3: 16 amortized min/max ops/px
 *   5x5: 66 amortized min/max ops/px
 *   7x7: 171 amortized min/max ops/px
 *
 * All networks are exhaustively verified over their full 0-1 sorted-run state
 * spaces and written in portable C so the compiler auto-vectorizes across x.
 */
#ifndef RANK_MEDIAN_NETWORKS_H
#define RANK_MEDIAN_NETWORKS_H

#define RANK_TILE 128

#define RANK_CE(TYPE, a, b)            \
    do {                               \
        TYPE _lo = RANK_MIN((a), (b)); \
        TYPE _hi = RANK_MAX((a), (b)); \
        (a) = _lo;                     \
        (b) = _hi;                     \
    } while (0)

#define DEFINE_RANK_MEDIAN_KERNELS(TAG, TYPE, PIXEL)                                   \
    static void rank_sort3_##TAG(                                                      \
        const TYPE *restrict src, TYPE dst[3][RANK_TILE], int w                        \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = PIXEL(src[i + 0]);                                               \
            TYPE v1 = PIXEL(src[i + 1]);                                               \
            TYPE v2 = PIXEL(src[i + 2]);                                               \
            RANK_CE(TYPE, v0, v2);                                                     \
            RANK_CE(TYPE, v0, v1);                                                     \
            RANK_CE(TYPE, v1, v2);                                                     \
            dst[0][i] = v0;                                                            \
            dst[1][i] = v1;                                                            \
            dst[2][i] = v2;                                                            \
        }                                                                              \
    }                                                                                  \
    static void rank_med2d_3_##TAG(                                                    \
        const TYPE r0[3][RANK_TILE],                                                   \
        const TYPE r1[3][RANK_TILE],                                                   \
        const TYPE r2[3][RANK_TILE],                                                   \
        TYPE *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = r0[0][i];                                                        \
            TYPE v1 = r0[1][i];                                                        \
            TYPE v2 = r0[2][i];                                                        \
            TYPE v3 = r1[0][i];                                                        \
            TYPE v4 = r1[1][i];                                                        \
            TYPE v5 = r1[2][i];                                                        \
            TYPE v6 = r2[0][i];                                                        \
            TYPE v7 = r2[1][i];                                                        \
            TYPE v8 = r2[2][i];                                                        \
            RANK_CE(TYPE, v1, v7);                                                     \
            v2 = RANK_MIN(v2, v5);                                                     \
            v6 = RANK_MAX(v3, v6);                                                     \
            v6 = RANK_MAX(v0, v6);                                                     \
            v2 = RANK_MIN(v2, v8);                                                     \
            v4 = RANK_MIN(v4, v7);                                                     \
            v4 = RANK_MAX(v1, v4);                                                     \
            RANK_CE(TYPE, v2, v6);                                                     \
            v4 = RANK_MIN(v4, v6);                                                     \
            v4 = RANK_MAX(v2, v4);                                                     \
            out[i] = PIXEL(v4);                                                        \
        }                                                                              \
    }                                                                                  \
    static void rank_joint2_core_3_##TAG(                                              \
        const TYPE r0[3][RANK_TILE],                                                   \
        const TYPE r1[3][RANK_TILE],                                                   \
        TYPE core_out[4][RANK_TILE],                                                   \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = r0[0][i];                                                        \
            TYPE v1 = r0[1][i];                                                        \
            TYPE v2 = r0[2][i];                                                        \
            TYPE v3 = r1[0][i];                                                        \
            TYPE v4 = r1[1][i];                                                        \
            TYPE v5 = r1[2][i];                                                        \
            v3 = RANK_MAX(v0, v3);                                                     \
            RANK_CE(TYPE, v1, v4);                                                     \
            v2 = RANK_MIN(v2, v5);                                                     \
            core_out[0][i] = v3;                                                       \
            core_out[1][i] = v1;                                                       \
            core_out[2][i] = v4;                                                       \
            core_out[3][i] = v2;                                                       \
        }                                                                              \
    }                                                                                  \
    static void rank_joint2_branch_3_##TAG(                                            \
        const TYPE core_out[4][RANK_TILE],                                             \
        const TYPE ext[3][RANK_TILE],                                                  \
        TYPE *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = core_out[0][i];                                                  \
            TYPE v1 = core_out[1][i];                                                  \
            TYPE v2 = core_out[2][i];                                                  \
            TYPE v3 = core_out[3][i];                                                  \
            TYPE v4 = ext[0][i];                                                       \
            TYPE v5 = ext[1][i];                                                       \
            TYPE v6 = ext[2][i];                                                       \
            v4 = RANK_MAX(v0, v4);                                                     \
            v5 = RANK_MAX(v1, v5);                                                     \
            v3 = RANK_MIN(v3, v6);                                                     \
            v2 = RANK_MIN(v2, v5);                                                     \
            RANK_CE(TYPE, v3, v4);                                                     \
            v2 = RANK_MIN(v2, v4);                                                     \
            v3 = RANK_MAX(v2, v3);                                                     \
            out[i] = PIXEL(v3);                                                        \
        }                                                                              \
    }                                                                                  \
    static void rank_median_3_##TAG(Imaging im, Imaging imOut, int xsize, int ysize) { \
        TYPE ring[4][3][RANK_TILE];                                                    \
        TYPE core_out[4][RANK_TILE];                                                   \
        for (int x0 = 0; x0 < xsize; x0 += RANK_TILE) {                                \
            int w = xsize - x0;                                                        \
            if (w > RANK_TILE) {                                                       \
                w = RANK_TILE;                                                         \
            }                                                                          \
            for (int r = 0; r < 2; r++) {                                              \
                rank_sort3_##TAG((const TYPE *)im->image[r] + x0, ring[r], w);         \
            }                                                                          \
            int head = 0;                                                              \
            int y = 0;                                                                 \
            for (; y + 1 < ysize; y += 2) {                                            \
                int s_n0 = (head + 2) % 4;                                             \
                int s_n1 = (head + 3) % 4;                                             \
                rank_sort3_##TAG((const TYPE *)im->image[y + 2] + x0, ring[s_n0], w);  \
                rank_sort3_##TAG((const TYPE *)im->image[y + 3] + x0, ring[s_n1], w);  \
                rank_joint2_core_3_##TAG(                                              \
                    ring[(head + 1) % 4], ring[(head + 2) % 4], core_out, w            \
                );                                                                     \
                rank_joint2_branch_3_##TAG(                                            \
                    core_out, ring[head], (TYPE *)imOut->image[y] + x0, w              \
                );                                                                     \
                rank_joint2_branch_3_##TAG(                                            \
                    core_out, ring[s_n1], (TYPE *)imOut->image[y + 1] + x0, w          \
                );                                                                     \
                head = (head + 2) % 4;                                                 \
            }                                                                          \
            if (y < ysize) {                                                           \
                int s_n0 = (head + 2) % 4;                                             \
                rank_sort3_##TAG((const TYPE *)im->image[y + 2] + x0, ring[s_n0], w);  \
                rank_med2d_3_##TAG(                                                    \
                    ring[(head + 0) % 4],                                              \
                    ring[(head + 1) % 4],                                              \
                    ring[(head + 2) % 4],                                              \
                    (TYPE *)imOut->image[y] + x0,                                      \
                    w                                                                  \
                );                                                                     \
            }                                                                          \
        }                                                                              \
    }                                                                                  \
    static void rank_sort5_##TAG(                                                      \
        const TYPE *restrict src, TYPE dst[5][RANK_TILE], int w                        \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = PIXEL(src[i + 0]);                                               \
            TYPE v1 = PIXEL(src[i + 1]);                                               \
            TYPE v2 = PIXEL(src[i + 2]);                                               \
            TYPE v3 = PIXEL(src[i + 3]);                                               \
            TYPE v4 = PIXEL(src[i + 4]);                                               \
            RANK_CE(TYPE, v0, v3);                                                     \
            RANK_CE(TYPE, v1, v4);                                                     \
            RANK_CE(TYPE, v0, v2);                                                     \
            RANK_CE(TYPE, v1, v3);                                                     \
            RANK_CE(TYPE, v0, v1);                                                     \
            RANK_CE(TYPE, v2, v4);                                                     \
            RANK_CE(TYPE, v1, v2);                                                     \
            RANK_CE(TYPE, v3, v4);                                                     \
            RANK_CE(TYPE, v2, v3);                                                     \
            dst[0][i] = v0;                                                            \
            dst[1][i] = v1;                                                            \
            dst[2][i] = v2;                                                            \
            dst[3][i] = v3;                                                            \
            dst[4][i] = v4;                                                            \
        }                                                                              \
    }                                                                                  \
    static void rank_med2d_5_##TAG(                                                    \
        const TYPE r0[5][RANK_TILE],                                                   \
        const TYPE r1[5][RANK_TILE],                                                   \
        const TYPE r2[5][RANK_TILE],                                                   \
        const TYPE r3[5][RANK_TILE],                                                   \
        const TYPE r4[5][RANK_TILE],                                                   \
        TYPE *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = r0[0][i];                                                        \
            TYPE v1 = r0[1][i];                                                        \
            TYPE v2 = r0[2][i];                                                        \
            TYPE v3 = r0[3][i];                                                        \
            TYPE v4 = r0[4][i];                                                        \
            TYPE v5 = r1[0][i];                                                        \
            TYPE v6 = r1[1][i];                                                        \
            TYPE v7 = r1[2][i];                                                        \
            TYPE v8 = r1[3][i];                                                        \
            TYPE v9 = r1[4][i];                                                        \
            TYPE v10 = r2[0][i];                                                       \
            TYPE v11 = r2[1][i];                                                       \
            TYPE v12 = r2[2][i];                                                       \
            TYPE v13 = r2[3][i];                                                       \
            TYPE v14 = r2[4][i];                                                       \
            TYPE v15 = r3[0][i];                                                       \
            TYPE v16 = r3[1][i];                                                       \
            TYPE v17 = r3[2][i];                                                       \
            TYPE v18 = r3[3][i];                                                       \
            TYPE v19 = r3[4][i];                                                       \
            TYPE v20 = r4[0][i];                                                       \
            TYPE v21 = r4[1][i];                                                       \
            TYPE v22 = r4[2][i];                                                       \
            TYPE v23 = r4[3][i];                                                       \
            TYPE v24 = r4[4][i];                                                       \
            RANK_CE(TYPE, v0, v20);                                                    \
            RANK_CE(TYPE, v1, v16);                                                    \
            RANK_CE(TYPE, v2, v7);                                                     \
            RANK_CE(TYPE, v3, v18);                                                    \
            RANK_CE(TYPE, v4, v19);                                                    \
            RANK_CE(TYPE, v5, v15);                                                    \
            RANK_CE(TYPE, v6, v21);                                                    \
            RANK_CE(TYPE, v8, v23);                                                    \
            RANK_CE(TYPE, v17, v22);                                                   \
            v6 = RANK_MAX(v1, v6);                                                     \
            RANK_CE(TYPE, v2, v17);                                                    \
            RANK_CE(TYPE, v3, v8);                                                     \
            RANK_CE(TYPE, v7, v22);                                                    \
            RANK_CE(TYPE, v15, v20);                                                   \
            RANK_CE(TYPE, v16, v21);                                                   \
            v18 = RANK_MIN(v18, v23);                                                  \
            v13 = RANK_MAX(v2, v13);                                                   \
            v15 = RANK_MAX(v3, v15);                                                   \
            RANK_CE(TYPE, v6, v16);                                                    \
            RANK_CE(TYPE, v7, v17);                                                    \
            RANK_CE(TYPE, v8, v18);                                                    \
            v9 = RANK_MIN(v9, v22);                                                    \
            v19 = RANK_MIN(v19, v21);                                                  \
            v15 = RANK_MAX(v0, v15);                                                   \
            v13 = RANK_MAX(v6, v13);                                                   \
            RANK_CE(TYPE, v7, v12);                                                    \
            RANK_CE(TYPE, v8, v16);                                                    \
            RANK_CE(TYPE, v9, v24);                                                    \
            v14 = RANK_MIN(v14, v17);                                                  \
            RANK_CE(TYPE, v4, v9);                                                     \
            v15 = RANK_MAX(v5, v15);                                                   \
            v10 = RANK_MAX(v7, v10);                                                   \
            v11 = RANK_MAX(v8, v11);                                                   \
            v13 = RANK_MIN(v13, v16);                                                  \
            v18 = RANK_MIN(v18, v24);                                                  \
            v9 = RANK_MIN(v9, v18);                                                    \
            RANK_CE(TYPE, v11, v14);                                                   \
            RANK_CE(TYPE, v12, v15);                                                   \
            RANK_CE(TYPE, v13, v20);                                                   \
            v13 = RANK_MAX(v10, v13);                                                  \
            v12 = RANK_MAX(v11, v12);                                                  \
            v15 = RANK_MIN(v15, v19);                                                  \
            RANK_CE(TYPE, v4, v13);                                                    \
            v9 = RANK_MIN(v9, v15);                                                    \
            RANK_CE(TYPE, v12, v20);                                                   \
            v12 = RANK_MAX(v4, v12);                                                   \
            v13 = RANK_MIN(v13, v14);                                                  \
            RANK_CE(TYPE, v9, v12);                                                    \
            v13 = RANK_MIN(v13, v20);                                                  \
            v13 = RANK_MAX(v9, v13);                                                   \
            v12 = RANK_MIN(v12, v13);                                                  \
            out[i] = PIXEL(v12);                                                       \
        }                                                                              \
    }                                                                                  \
    static void rank_joint2_core_5_##TAG(                                              \
        const TYPE r0[5][RANK_TILE],                                                   \
        const TYPE r1[5][RANK_TILE],                                                   \
        const TYPE r2[5][RANK_TILE],                                                   \
        const TYPE r3[5][RANK_TILE],                                                   \
        TYPE core_out[6][RANK_TILE],                                                   \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = r0[0][i];                                                        \
            TYPE v1 = r0[1][i];                                                        \
            TYPE v2 = r0[2][i];                                                        \
            TYPE v3 = r0[3][i];                                                        \
            TYPE v4 = r0[4][i];                                                        \
            TYPE v5 = r1[0][i];                                                        \
            TYPE v6 = r1[1][i];                                                        \
            TYPE v7 = r1[2][i];                                                        \
            TYPE v8 = r1[3][i];                                                        \
            TYPE v9 = r1[4][i];                                                        \
            TYPE v10 = r2[0][i];                                                       \
            TYPE v11 = r2[1][i];                                                       \
            TYPE v12 = r2[2][i];                                                       \
            TYPE v13 = r2[3][i];                                                       \
            TYPE v14 = r2[4][i];                                                       \
            TYPE v15 = r3[0][i];                                                       \
            TYPE v16 = r3[1][i];                                                       \
            TYPE v17 = r3[2][i];                                                       \
            TYPE v18 = r3[3][i];                                                       \
            TYPE v19 = r3[4][i];                                                       \
            RANK_CE(TYPE, v0, v5);                                                     \
            RANK_CE(TYPE, v1, v6);                                                     \
            RANK_CE(TYPE, v2, v10);                                                    \
            RANK_CE(TYPE, v3, v8);                                                     \
            RANK_CE(TYPE, v4, v19);                                                    \
            RANK_CE(TYPE, v11, v16);                                                   \
            RANK_CE(TYPE, v13, v18);                                                   \
            RANK_CE(TYPE, v2, v17);                                                    \
            RANK_CE(TYPE, v3, v6);                                                     \
            RANK_CE(TYPE, v4, v9);                                                     \
            RANK_CE(TYPE, v5, v15);                                                    \
            RANK_CE(TYPE, v7, v10);                                                    \
            RANK_CE(TYPE, v13, v16);                                                   \
            v14 = RANK_MIN(v14, v19);                                                  \
            v5 = RANK_MAX(v0, v5);                                                     \
            v13 = RANK_MAX(v1, v13);                                                   \
            v11 = RANK_MAX(v3, v11);                                                   \
            v6 = RANK_MIN(v6, v18);                                                    \
            v8 = RANK_MIN(v8, v16);                                                    \
            v9 = RANK_MIN(v9, v14);                                                    \
            RANK_CE(TYPE, v12, v15);                                                   \
            RANK_CE(TYPE, v4, v12);                                                    \
            RANK_CE(TYPE, v6, v13);                                                    \
            RANK_CE(TYPE, v8, v11);                                                    \
            RANK_CE(TYPE, v9, v17);                                                    \
            v4 = RANK_MAX(v2, v4);                                                     \
            RANK_CE(TYPE, v7, v9);                                                     \
            v10 = RANK_MIN(v10, v17);                                                  \
            v7 = RANK_MAX(v4, v7);                                                     \
            RANK_CE(TYPE, v9, v12);                                                    \
            RANK_CE(TYPE, v10, v15);                                                   \
            v7 = RANK_MAX(v5, v7);                                                     \
            RANK_CE(TYPE, v9, v10);                                                    \
            v12 = RANK_MIN(v12, v15);                                                  \
            RANK_CE(TYPE, v6, v7);                                                     \
            RANK_CE(TYPE, v8, v9);                                                     \
            RANK_CE(TYPE, v10, v13);                                                   \
            RANK_CE(TYPE, v11, v12);                                                   \
            v8 = RANK_MAX(v6, v8);                                                     \
            RANK_CE(TYPE, v7, v9);                                                     \
            RANK_CE(TYPE, v10, v11);                                                   \
            v12 = RANK_MIN(v12, v13);                                                  \
            RANK_CE(TYPE, v7, v8);                                                     \
            RANK_CE(TYPE, v9, v10);                                                    \
            RANK_CE(TYPE, v11, v12);                                                   \
            core_out[0][i] = v7;                                                       \
            core_out[1][i] = v8;                                                       \
            core_out[2][i] = v9;                                                       \
            core_out[3][i] = v10;                                                      \
            core_out[4][i] = v11;                                                      \
            core_out[5][i] = v12;                                                      \
        }                                                                              \
    }                                                                                  \
    static void rank_joint2_branch_5_##TAG(                                            \
        const TYPE core_out[6][RANK_TILE],                                             \
        const TYPE ext[5][RANK_TILE],                                                  \
        TYPE *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = core_out[0][i];                                                  \
            TYPE v1 = core_out[1][i];                                                  \
            TYPE v2 = core_out[2][i];                                                  \
            TYPE v3 = core_out[3][i];                                                  \
            TYPE v4 = core_out[4][i];                                                  \
            TYPE v5 = core_out[5][i];                                                  \
            TYPE v6 = ext[0][i];                                                       \
            TYPE v7 = ext[1][i];                                                       \
            TYPE v8 = ext[2][i];                                                       \
            TYPE v9 = ext[3][i];                                                       \
            TYPE v10 = ext[4][i];                                                      \
            v10 = RANK_MAX(v0, v10);                                                   \
            v9 = RANK_MAX(v1, v9);                                                     \
            v8 = RANK_MAX(v2, v8);                                                     \
            v7 = RANK_MAX(v3, v7);                                                     \
            v6 = RANK_MAX(v4, v6);                                                     \
            v7 = RANK_MIN(v7, v8);                                                     \
            v9 = RANK_MIN(v9, v10);                                                    \
            v5 = RANK_MIN(v5, v9);                                                     \
            v6 = RANK_MIN(v6, v7);                                                     \
            v5 = RANK_MIN(v5, v6);                                                     \
            out[i] = PIXEL(v5);                                                        \
        }                                                                              \
    }                                                                                  \
    static void rank_median_5_##TAG(Imaging im, Imaging imOut, int xsize, int ysize) { \
        TYPE ring[6][5][RANK_TILE];                                                    \
        TYPE core_out[6][RANK_TILE];                                                   \
        for (int x0 = 0; x0 < xsize; x0 += RANK_TILE) {                                \
            int w = xsize - x0;                                                        \
            if (w > RANK_TILE) {                                                       \
                w = RANK_TILE;                                                         \
            }                                                                          \
            for (int r = 0; r < 4; r++) {                                              \
                rank_sort5_##TAG((const TYPE *)im->image[r] + x0, ring[r], w);         \
            }                                                                          \
            int head = 0;                                                              \
            int y = 0;                                                                 \
            for (; y + 1 < ysize; y += 2) {                                            \
                int s_n0 = (head + 4) % 6;                                             \
                int s_n1 = (head + 5) % 6;                                             \
                rank_sort5_##TAG((const TYPE *)im->image[y + 4] + x0, ring[s_n0], w);  \
                rank_sort5_##TAG((const TYPE *)im->image[y + 5] + x0, ring[s_n1], w);  \
                rank_joint2_core_5_##TAG(                                              \
                    ring[(head + 1) % 6],                                              \
                    ring[(head + 2) % 6],                                              \
                    ring[(head + 3) % 6],                                              \
                    ring[(head + 4) % 6],                                              \
                    core_out,                                                          \
                    w                                                                  \
                );                                                                     \
                rank_joint2_branch_5_##TAG(                                            \
                    core_out, ring[head], (TYPE *)imOut->image[y] + x0, w              \
                );                                                                     \
                rank_joint2_branch_5_##TAG(                                            \
                    core_out, ring[s_n1], (TYPE *)imOut->image[y + 1] + x0, w          \
                );                                                                     \
                head = (head + 2) % 6;                                                 \
            }                                                                          \
            if (y < ysize) {                                                           \
                int s_n0 = (head + 4) % 6;                                             \
                rank_sort5_##TAG((const TYPE *)im->image[y + 4] + x0, ring[s_n0], w);  \
                rank_med2d_5_##TAG(                                                    \
                    ring[(head + 0) % 6],                                              \
                    ring[(head + 1) % 6],                                              \
                    ring[(head + 2) % 6],                                              \
                    ring[(head + 3) % 6],                                              \
                    ring[(head + 4) % 6],                                              \
                    (TYPE *)imOut->image[y] + x0,                                      \
                    w                                                                  \
                );                                                                     \
            }                                                                          \
        }                                                                              \
    }                                                                                  \
    static void rank_sort7_##TAG(                                                      \
        const TYPE *restrict src, TYPE dst[7][RANK_TILE], int w                        \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = PIXEL(src[i + 0]);                                               \
            TYPE v1 = PIXEL(src[i + 1]);                                               \
            TYPE v2 = PIXEL(src[i + 2]);                                               \
            TYPE v3 = PIXEL(src[i + 3]);                                               \
            TYPE v4 = PIXEL(src[i + 4]);                                               \
            TYPE v5 = PIXEL(src[i + 5]);                                               \
            TYPE v6 = PIXEL(src[i + 6]);                                               \
            RANK_CE(TYPE, v0, v6);                                                     \
            RANK_CE(TYPE, v2, v3);                                                     \
            RANK_CE(TYPE, v4, v5);                                                     \
            RANK_CE(TYPE, v0, v2);                                                     \
            RANK_CE(TYPE, v1, v4);                                                     \
            RANK_CE(TYPE, v3, v6);                                                     \
            RANK_CE(TYPE, v0, v1);                                                     \
            RANK_CE(TYPE, v2, v5);                                                     \
            RANK_CE(TYPE, v3, v4);                                                     \
            RANK_CE(TYPE, v1, v2);                                                     \
            RANK_CE(TYPE, v4, v6);                                                     \
            RANK_CE(TYPE, v2, v3);                                                     \
            RANK_CE(TYPE, v4, v5);                                                     \
            RANK_CE(TYPE, v1, v2);                                                     \
            RANK_CE(TYPE, v3, v4);                                                     \
            RANK_CE(TYPE, v5, v6);                                                     \
            dst[0][i] = v0;                                                            \
            dst[1][i] = v1;                                                            \
            dst[2][i] = v2;                                                            \
            dst[3][i] = v3;                                                            \
            dst[4][i] = v4;                                                            \
            dst[5][i] = v5;                                                            \
            dst[6][i] = v6;                                                            \
        }                                                                              \
    }                                                                                  \
    static void rank_med2d_7_##TAG(                                                    \
        const TYPE r0[7][RANK_TILE],                                                   \
        const TYPE r1[7][RANK_TILE],                                                   \
        const TYPE r2[7][RANK_TILE],                                                   \
        const TYPE r3[7][RANK_TILE],                                                   \
        const TYPE r4[7][RANK_TILE],                                                   \
        const TYPE r5[7][RANK_TILE],                                                   \
        const TYPE r6[7][RANK_TILE],                                                   \
        TYPE *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = r0[0][i];                                                        \
            TYPE v1 = r0[1][i];                                                        \
            TYPE v2 = r0[2][i];                                                        \
            TYPE v3 = r0[3][i];                                                        \
            TYPE v4 = r0[4][i];                                                        \
            TYPE v5 = r0[5][i];                                                        \
            TYPE v6 = r0[6][i];                                                        \
            TYPE v7 = r1[0][i];                                                        \
            TYPE v8 = r1[1][i];                                                        \
            TYPE v9 = r1[2][i];                                                        \
            TYPE v10 = r1[3][i];                                                       \
            TYPE v11 = r1[4][i];                                                       \
            TYPE v12 = r1[5][i];                                                       \
            TYPE v13 = r1[6][i];                                                       \
            TYPE v14 = r2[0][i];                                                       \
            TYPE v15 = r2[1][i];                                                       \
            TYPE v16 = r2[2][i];                                                       \
            TYPE v17 = r2[3][i];                                                       \
            TYPE v18 = r2[4][i];                                                       \
            TYPE v19 = r2[5][i];                                                       \
            TYPE v20 = r2[6][i];                                                       \
            TYPE v21 = r3[0][i];                                                       \
            TYPE v22 = r3[1][i];                                                       \
            TYPE v23 = r3[2][i];                                                       \
            TYPE v24 = r3[3][i];                                                       \
            TYPE v25 = r3[4][i];                                                       \
            TYPE v26 = r3[5][i];                                                       \
            TYPE v27 = r3[6][i];                                                       \
            TYPE v28 = r4[0][i];                                                       \
            TYPE v29 = r4[1][i];                                                       \
            TYPE v30 = r4[2][i];                                                       \
            TYPE v31 = r4[3][i];                                                       \
            TYPE v32 = r4[4][i];                                                       \
            TYPE v33 = r4[5][i];                                                       \
            TYPE v34 = r4[6][i];                                                       \
            TYPE v35 = r5[0][i];                                                       \
            TYPE v36 = r5[1][i];                                                       \
            TYPE v37 = r5[2][i];                                                       \
            TYPE v38 = r5[3][i];                                                       \
            TYPE v39 = r5[4][i];                                                       \
            TYPE v40 = r5[5][i];                                                       \
            TYPE v41 = r5[6][i];                                                       \
            TYPE v42 = r6[0][i];                                                       \
            TYPE v43 = r6[1][i];                                                       \
            TYPE v44 = r6[2][i];                                                       \
            TYPE v45 = r6[3][i];                                                       \
            TYPE v46 = r6[4][i];                                                       \
            TYPE v47 = r6[5][i];                                                       \
            TYPE v48 = r6[6][i];                                                       \
            RANK_CE(TYPE, v0, v42);                                                    \
            RANK_CE(TYPE, v1, v43);                                                    \
            RANK_CE(TYPE, v2, v44);                                                    \
            RANK_CE(TYPE, v3, v45);                                                    \
            RANK_CE(TYPE, v4, v46);                                                    \
            RANK_CE(TYPE, v5, v47);                                                    \
            RANK_CE(TYPE, v6, v48);                                                    \
            RANK_CE(TYPE, v7, v35);                                                    \
            RANK_CE(TYPE, v9, v37);                                                    \
            RANK_CE(TYPE, v14, v21);                                                   \
            RANK_CE(TYPE, v15, v22);                                                   \
            RANK_CE(TYPE, v16, v30);                                                   \
            RANK_CE(TYPE, v17, v24);                                                   \
            RANK_CE(TYPE, v18, v25);                                                   \
            RANK_CE(TYPE, v19, v26);                                                   \
            RANK_CE(TYPE, v20, v27);                                                   \
            RANK_CE(TYPE, v29, v36);                                                   \
            RANK_CE(TYPE, v31, v38);                                                   \
            RANK_CE(TYPE, v32, v39);                                                   \
            RANK_CE(TYPE, v33, v40);                                                   \
            RANK_CE(TYPE, v34, v41);                                                   \
            v7 = RANK_MAX(v0, v7);                                                     \
            RANK_CE(TYPE, v1, v15);                                                    \
            RANK_CE(TYPE, v3, v17);                                                    \
            RANK_CE(TYPE, v4, v18);                                                    \
            RANK_CE(TYPE, v5, v19);                                                    \
            RANK_CE(TYPE, v6, v20);                                                    \
            RANK_CE(TYPE, v8, v29);                                                    \
            RANK_CE(TYPE, v9, v16);                                                    \
            RANK_CE(TYPE, v10, v31);                                                   \
            RANK_CE(TYPE, v11, v32);                                                   \
            RANK_CE(TYPE, v12, v33);                                                   \
            RANK_CE(TYPE, v13, v34);                                                   \
            RANK_CE(TYPE, v21, v28);                                                   \
            RANK_CE(TYPE, v22, v43);                                                   \
            RANK_CE(TYPE, v23, v37);                                                   \
            RANK_CE(TYPE, v24, v45);                                                   \
            RANK_CE(TYPE, v25, v46);                                                   \
            RANK_CE(TYPE, v26, v47);                                                   \
            v27 = RANK_MIN(v27, v48);                                                  \
            RANK_CE(TYPE, v30, v44);                                                   \
            RANK_CE(TYPE, v35, v42);                                                   \
            v8 = RANK_MAX(v1, v8);                                                     \
            v9 = RANK_MAX(v2, v9);                                                     \
            v10 = RANK_MAX(v3, v10);                                                   \
            RANK_CE(TYPE, v4, v11);                                                    \
            RANK_CE(TYPE, v5, v12);                                                    \
            RANK_CE(TYPE, v6, v13);                                                    \
            v21 = RANK_MAX(v7, v21);                                                   \
            v35 = RANK_MAX(v14, v35);                                                  \
            RANK_CE(TYPE, v15, v36);                                                   \
            RANK_CE(TYPE, v17, v38);                                                   \
            RANK_CE(TYPE, v18, v39);                                                   \
            RANK_CE(TYPE, v19, v40);                                                   \
            v20 = RANK_MIN(v20, v41);                                                  \
            RANK_CE(TYPE, v22, v29);                                                   \
            RANK_CE(TYPE, v23, v30);                                                   \
            RANK_CE(TYPE, v24, v31);                                                   \
            RANK_CE(TYPE, v25, v32);                                                   \
            RANK_CE(TYPE, v26, v33);                                                   \
            v27 = RANK_MIN(v27, v34);                                                  \
            RANK_CE(TYPE, v28, v42);                                                   \
            RANK_CE(TYPE, v37, v44);                                                   \
            v15 = RANK_MAX(v8, v15);                                                   \
            RANK_CE(TYPE, v9, v16);                                                    \
            RANK_CE(TYPE, v10, v17);                                                   \
            RANK_CE(TYPE, v11, v18);                                                   \
            RANK_CE(TYPE, v12, v19);                                                   \
            RANK_CE(TYPE, v13, v20);                                                   \
            RANK_CE(TYPE, v21, v35);                                                   \
            RANK_CE(TYPE, v29, v43);                                                   \
            RANK_CE(TYPE, v30, v37);                                                   \
            RANK_CE(TYPE, v31, v45);                                                   \
            v32 = RANK_MIN(v32, v46);                                                  \
            v33 = RANK_MIN(v33, v47);                                                  \
            v23 = RANK_MAX(v9, v23);                                                   \
            v22 = RANK_MAX(v15, v22);                                                  \
            RANK_CE(TYPE, v16, v30);                                                   \
            RANK_CE(TYPE, v17, v24);                                                   \
            RANK_CE(TYPE, v18, v25);                                                   \
            RANK_CE(TYPE, v19, v26);                                                   \
            v20 = RANK_MIN(v20, v27);                                                  \
            v28 = RANK_MAX(v21, v28);                                                  \
            RANK_CE(TYPE, v29, v36);                                                   \
            RANK_CE(TYPE, v31, v38);                                                   \
            v32 = RANK_MIN(v32, v39);                                                  \
            v33 = RANK_MIN(v33, v40);                                                  \
            RANK_CE(TYPE, v10, v17);                                                   \
            RANK_CE(TYPE, v11, v18);                                                   \
            RANK_CE(TYPE, v12, v19);                                                   \
            RANK_CE(TYPE, v13, v20);                                                   \
            RANK_CE(TYPE, v16, v23);                                                   \
            RANK_CE(TYPE, v22, v29);                                                   \
            RANK_CE(TYPE, v24, v31);                                                   \
            RANK_CE(TYPE, v25, v32);                                                   \
            v26 = RANK_MIN(v26, v33);                                                  \
            RANK_CE(TYPE, v28, v35);                                                   \
            RANK_CE(TYPE, v30, v37);                                                   \
            RANK_CE(TYPE, v36, v43);                                                   \
            v38 = RANK_MIN(v38, v45);                                                  \
            RANK_CE(TYPE, v5, v30);                                                    \
            v23 = RANK_MAX(v11, v23);                                                  \
            RANK_CE(TYPE, v12, v24);                                                   \
            RANK_CE(TYPE, v13, v19);                                                   \
            v29 = RANK_MAX(v16, v29);                                                  \
            v18 = RANK_MIN(v18, v44);                                                  \
            v20 = RANK_MIN(v20, v26);                                                  \
            v28 = RANK_MAX(v22, v28);                                                  \
            v25 = RANK_MIN(v25, v37);                                                  \
            v32 = RANK_MIN(v32, v38);                                                  \
            v5 = RANK_MAX(v4, v5);                                                     \
            RANK_CE(TYPE, v6, v25);                                                    \
            v29 = RANK_MAX(v12, v29);                                                  \
            v13 = RANK_MIN(v13, v31);                                                  \
            v28 = RANK_MAX(v17, v28);                                                  \
            RANK_CE(TYPE, v18, v30);                                                   \
            v19 = RANK_MIN(v19, v36);                                                  \
            v32 = RANK_MIN(v32, v43);                                                  \
            v28 = RANK_MAX(v5, v28);                                                   \
            RANK_CE(TYPE, v6, v42);                                                    \
            v32 = RANK_MAX(v10, v32);                                                  \
            RANK_CE(TYPE, v13, v35);                                                   \
            v28 = RANK_MAX(v6, v28);                                                   \
            v18 = RANK_MAX(v13, v18);                                                  \
            v24 = RANK_MIN(v24, v32);                                                  \
            v25 = RANK_MIN(v25, v35);                                                  \
            RANK_CE(TYPE, v29, v42);                                                   \
            RANK_CE(TYPE, v18, v24);                                                   \
            RANK_CE(TYPE, v19, v28);                                                   \
            v20 = RANK_MIN(v20, v42);                                                  \
            v29 = RANK_MAX(v18, v29);                                                  \
            v23 = RANK_MAX(v19, v23);                                                  \
            v20 = RANK_MIN(v20, v30);                                                  \
            RANK_CE(TYPE, v25, v28);                                                   \
            RANK_CE(TYPE, v20, v29);                                                   \
            RANK_CE(TYPE, v23, v25);                                                   \
            v24 = RANK_MIN(v24, v28);                                                  \
            v23 = RANK_MAX(v20, v23);                                                  \
            v25 = RANK_MIN(v25, v29);                                                  \
            RANK_CE(TYPE, v24, v25);                                                   \
            v24 = RANK_MAX(v23, v24);                                                  \
            v24 = RANK_MIN(v24, v25);                                                  \
            out[i] = PIXEL(v24);                                                       \
        }                                                                              \
    }                                                                                  \
    static void rank_joint2_core_7_##TAG(                                              \
        const TYPE r0[7][RANK_TILE],                                                   \
        const TYPE r1[7][RANK_TILE],                                                   \
        const TYPE r2[7][RANK_TILE],                                                   \
        const TYPE r3[7][RANK_TILE],                                                   \
        const TYPE r4[7][RANK_TILE],                                                   \
        const TYPE r5[7][RANK_TILE],                                                   \
        TYPE core_out[8][RANK_TILE],                                                   \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = r0[0][i];                                                        \
            TYPE v1 = r0[1][i];                                                        \
            TYPE v2 = r0[2][i];                                                        \
            TYPE v3 = r0[3][i];                                                        \
            TYPE v4 = r0[4][i];                                                        \
            TYPE v5 = r0[5][i];                                                        \
            TYPE v6 = r0[6][i];                                                        \
            TYPE v7 = r1[0][i];                                                        \
            TYPE v8 = r1[1][i];                                                        \
            TYPE v9 = r1[2][i];                                                        \
            TYPE v10 = r1[3][i];                                                       \
            TYPE v11 = r1[4][i];                                                       \
            TYPE v12 = r1[5][i];                                                       \
            TYPE v13 = r1[6][i];                                                       \
            TYPE v14 = r2[0][i];                                                       \
            TYPE v15 = r2[1][i];                                                       \
            TYPE v16 = r2[2][i];                                                       \
            TYPE v17 = r2[3][i];                                                       \
            TYPE v18 = r2[4][i];                                                       \
            TYPE v19 = r2[5][i];                                                       \
            TYPE v20 = r2[6][i];                                                       \
            TYPE v21 = r3[0][i];                                                       \
            TYPE v22 = r3[1][i];                                                       \
            TYPE v23 = r3[2][i];                                                       \
            TYPE v24 = r3[3][i];                                                       \
            TYPE v25 = r3[4][i];                                                       \
            TYPE v26 = r3[5][i];                                                       \
            TYPE v27 = r3[6][i];                                                       \
            TYPE v28 = r4[0][i];                                                       \
            TYPE v29 = r4[1][i];                                                       \
            TYPE v30 = r4[2][i];                                                       \
            TYPE v31 = r4[3][i];                                                       \
            TYPE v32 = r4[4][i];                                                       \
            TYPE v33 = r4[5][i];                                                       \
            TYPE v34 = r4[6][i];                                                       \
            TYPE v35 = r5[0][i];                                                       \
            TYPE v36 = r5[1][i];                                                       \
            TYPE v37 = r5[2][i];                                                       \
            TYPE v38 = r5[3][i];                                                       \
            TYPE v39 = r5[4][i];                                                       \
            TYPE v40 = r5[5][i];                                                       \
            TYPE v41 = r5[6][i];                                                       \
            RANK_CE(TYPE, v0, v35);                                                    \
            RANK_CE(TYPE, v1, v36);                                                    \
            RANK_CE(TYPE, v2, v37);                                                    \
            RANK_CE(TYPE, v3, v38);                                                    \
            RANK_CE(TYPE, v4, v39);                                                    \
            RANK_CE(TYPE, v5, v40);                                                    \
            RANK_CE(TYPE, v6, v41);                                                    \
            RANK_CE(TYPE, v7, v21);                                                    \
            RANK_CE(TYPE, v8, v22);                                                    \
            RANK_CE(TYPE, v9, v23);                                                    \
            RANK_CE(TYPE, v10, v24);                                                   \
            RANK_CE(TYPE, v11, v25);                                                   \
            RANK_CE(TYPE, v12, v26);                                                   \
            RANK_CE(TYPE, v13, v27);                                                   \
            RANK_CE(TYPE, v14, v28);                                                   \
            RANK_CE(TYPE, v15, v29);                                                   \
            RANK_CE(TYPE, v16, v30);                                                   \
            RANK_CE(TYPE, v17, v31);                                                   \
            RANK_CE(TYPE, v18, v32);                                                   \
            RANK_CE(TYPE, v19, v33);                                                   \
            RANK_CE(TYPE, v20, v34);                                                   \
            v14 = RANK_MAX(v7, v14);                                                   \
            RANK_CE(TYPE, v8, v15);                                                    \
            RANK_CE(TYPE, v9, v16);                                                    \
            RANK_CE(TYPE, v10, v17);                                                   \
            RANK_CE(TYPE, v11, v18);                                                   \
            RANK_CE(TYPE, v12, v19);                                                   \
            RANK_CE(TYPE, v13, v20);                                                   \
            RANK_CE(TYPE, v21, v28);                                                   \
            RANK_CE(TYPE, v22, v29);                                                   \
            RANK_CE(TYPE, v23, v30);                                                   \
            RANK_CE(TYPE, v24, v31);                                                   \
            RANK_CE(TYPE, v25, v32);                                                   \
            RANK_CE(TYPE, v26, v33);                                                   \
            v27 = RANK_MIN(v27, v34);                                                  \
            v21 = RANK_MAX(v0, v21);                                                   \
            RANK_CE(TYPE, v1, v22);                                                    \
            RANK_CE(TYPE, v2, v23);                                                    \
            RANK_CE(TYPE, v3, v24);                                                    \
            RANK_CE(TYPE, v4, v25);                                                    \
            RANK_CE(TYPE, v5, v26);                                                    \
            RANK_CE(TYPE, v6, v27);                                                    \
            RANK_CE(TYPE, v14, v35);                                                   \
            RANK_CE(TYPE, v15, v36);                                                   \
            RANK_CE(TYPE, v16, v37);                                                   \
            RANK_CE(TYPE, v17, v38);                                                   \
            RANK_CE(TYPE, v18, v39);                                                   \
            RANK_CE(TYPE, v19, v40);                                                   \
            v20 = RANK_MIN(v20, v41);                                                  \
            v8 = RANK_MAX(v1, v8);                                                     \
            v9 = RANK_MAX(v2, v9);                                                     \
            RANK_CE(TYPE, v3, v10);                                                    \
            RANK_CE(TYPE, v4, v11);                                                    \
            RANK_CE(TYPE, v5, v12);                                                    \
            RANK_CE(TYPE, v6, v13);                                                    \
            v21 = RANK_MAX(v14, v21);                                                  \
            RANK_CE(TYPE, v15, v22);                                                   \
            RANK_CE(TYPE, v16, v23);                                                   \
            RANK_CE(TYPE, v17, v24);                                                   \
            RANK_CE(TYPE, v18, v25);                                                   \
            RANK_CE(TYPE, v19, v26);                                                   \
            v20 = RANK_MIN(v20, v27);                                                  \
            RANK_CE(TYPE, v28, v35);                                                   \
            RANK_CE(TYPE, v29, v36);                                                   \
            RANK_CE(TYPE, v30, v37);                                                   \
            RANK_CE(TYPE, v31, v38);                                                   \
            v32 = RANK_MIN(v32, v39);                                                  \
            v33 = RANK_MIN(v33, v40);                                                  \
            v5 = RANK_MIN(v5, v38);                                                    \
            v15 = RANK_MAX(v8, v15);                                                   \
            RANK_CE(TYPE, v9, v16);                                                    \
            RANK_CE(TYPE, v10, v17);                                                   \
            RANK_CE(TYPE, v11, v18);                                                   \
            RANK_CE(TYPE, v12, v19);                                                   \
            RANK_CE(TYPE, v13, v20);                                                   \
            RANK_CE(TYPE, v21, v28);                                                   \
            RANK_CE(TYPE, v22, v29);                                                   \
            RANK_CE(TYPE, v23, v30);                                                   \
            RANK_CE(TYPE, v24, v31);                                                   \
            RANK_CE(TYPE, v25, v32);                                                   \
            v26 = RANK_MIN(v26, v33);                                                  \
            RANK_CE(TYPE, v12, v25);                                                   \
            v13 = RANK_MIN(v13, v37);                                                  \
            v21 = RANK_MAX(v15, v21);                                                  \
            RANK_CE(TYPE, v16, v29);                                                   \
            RANK_CE(TYPE, v17, v36);                                                   \
            v19 = RANK_MIN(v19, v31);                                                  \
            RANK_CE(TYPE, v23, v35);                                                   \
            v29 = RANK_MAX(v3, v29);                                                   \
            v16 = RANK_MAX(v5, v16);                                                   \
            RANK_CE(TYPE, v6, v12);                                                    \
            v17 = RANK_MAX(v9, v17);                                                   \
            RANK_CE(TYPE, v13, v24);                                                   \
            RANK_CE(TYPE, v18, v36);                                                   \
            v25 = RANK_MIN(v25, v32);                                                  \
            v26 = RANK_MIN(v26, v35);                                                  \
            v21 = RANK_MAX(v6, v21);                                                   \
            RANK_CE(TYPE, v11, v16);                                                   \
            RANK_CE(TYPE, v12, v30);                                                   \
            RANK_CE(TYPE, v18, v23);                                                   \
            v20 = RANK_MIN(v20, v26);                                                  \
            v22 = RANK_MAX(v11, v22);                                                  \
            RANK_CE(TYPE, v12, v23);                                                   \
            RANK_CE(TYPE, v16, v29);                                                   \
            RANK_CE(TYPE, v18, v28);                                                   \
            RANK_CE(TYPE, v20, v21);                                                   \
            v30 = RANK_MIN(v30, v36);                                                  \
            v28 = RANK_MAX(v4, v28);                                                   \
            v18 = RANK_MAX(v10, v18);                                                  \
            RANK_CE(TYPE, v12, v22);                                                   \
            RANK_CE(TYPE, v19, v29);                                                   \
            v25 = RANK_MIN(v25, v30);                                                  \
            RANK_CE(TYPE, v13, v28);                                                   \
            RANK_CE(TYPE, v16, v18);                                                   \
            RANK_CE(TYPE, v19, v23);                                                   \
            v24 = RANK_MIN(v24, v29);                                                  \
            RANK_CE(TYPE, v12, v18);                                                   \
            RANK_CE(TYPE, v13, v17);                                                   \
            RANK_CE(TYPE, v19, v22);                                                   \
            RANK_CE(TYPE, v21, v24);                                                   \
            RANK_CE(TYPE, v23, v25);                                                   \
            v16 = RANK_MAX(v12, v16);                                                  \
            RANK_CE(TYPE, v17, v20);                                                   \
            RANK_CE(TYPE, v18, v19);                                                   \
            RANK_CE(TYPE, v21, v28);                                                   \
            v17 = RANK_MAX(v16, v17);                                                  \
            RANK_CE(TYPE, v20, v21);                                                   \
            RANK_CE(TYPE, v23, v28);                                                   \
            RANK_CE(TYPE, v13, v17);                                                   \
            RANK_CE(TYPE, v18, v20);                                                   \
            RANK_CE(TYPE, v19, v21);                                                   \
            RANK_CE(TYPE, v22, v23);                                                   \
            v24 = RANK_MIN(v24, v28);                                                  \
            v18 = RANK_MAX(v13, v18);                                                  \
            RANK_CE(TYPE, v17, v19);                                                   \
            RANK_CE(TYPE, v20, v22);                                                   \
            RANK_CE(TYPE, v21, v23);                                                   \
            v24 = RANK_MIN(v24, v25);                                                  \
            RANK_CE(TYPE, v17, v18);                                                   \
            RANK_CE(TYPE, v19, v20);                                                   \
            RANK_CE(TYPE, v21, v22);                                                   \
            RANK_CE(TYPE, v23, v24);                                                   \
            core_out[0][i] = v17;                                                      \
            core_out[1][i] = v18;                                                      \
            core_out[2][i] = v19;                                                      \
            core_out[3][i] = v20;                                                      \
            core_out[4][i] = v21;                                                      \
            core_out[5][i] = v22;                                                      \
            core_out[6][i] = v23;                                                      \
            core_out[7][i] = v24;                                                      \
        }                                                                              \
    }                                                                                  \
    static void rank_joint2_branch_7_##TAG(                                            \
        const TYPE core_out[8][RANK_TILE],                                             \
        const TYPE ext[7][RANK_TILE],                                                  \
        TYPE *restrict out,                                                            \
        int w                                                                          \
    ) {                                                                                \
        for (int i = 0; i < w; i++) {                                                  \
            TYPE v0 = core_out[0][i];                                                  \
            TYPE v1 = core_out[1][i];                                                  \
            TYPE v2 = core_out[2][i];                                                  \
            TYPE v3 = core_out[3][i];                                                  \
            TYPE v4 = core_out[4][i];                                                  \
            TYPE v5 = core_out[5][i];                                                  \
            TYPE v6 = core_out[6][i];                                                  \
            TYPE v7 = core_out[7][i];                                                  \
            TYPE v8 = ext[0][i];                                                       \
            TYPE v9 = ext[1][i];                                                       \
            TYPE v10 = ext[2][i];                                                      \
            TYPE v11 = ext[3][i];                                                      \
            TYPE v12 = ext[4][i];                                                      \
            TYPE v13 = ext[5][i];                                                      \
            TYPE v14 = ext[6][i];                                                      \
            v14 = RANK_MAX(v0, v14);                                                   \
            v8 = RANK_MAX(v1, v8);                                                     \
            v2 = RANK_MIN(v2, v13);                                                    \
            v4 = RANK_MIN(v4, v12);                                                    \
            v9 = RANK_MAX(v5, v9);                                                     \
            v6 = RANK_MIN(v6, v10);                                                    \
            v7 = RANK_MIN(v7, v11);                                                    \
            v4 = RANK_MAX(v2, v4);                                                     \
            v3 = RANK_MIN(v3, v14);                                                    \
            v8 = RANK_MAX(v6, v8);                                                     \
            v7 = RANK_MIN(v7, v9);                                                     \
            v7 = RANK_MAX(v3, v7);                                                     \
            v8 = RANK_MAX(v4, v8);                                                     \
            v7 = RANK_MIN(v7, v8);                                                     \
            out[i] = PIXEL(v7);                                                        \
        }                                                                              \
    }                                                                                  \
    static void rank_median_7_##TAG(Imaging im, Imaging imOut, int xsize, int ysize) { \
        TYPE ring[8][7][RANK_TILE];                                                    \
        TYPE core_out[8][RANK_TILE];                                                   \
        for (int x0 = 0; x0 < xsize; x0 += RANK_TILE) {                                \
            int w = xsize - x0;                                                        \
            if (w > RANK_TILE) {                                                       \
                w = RANK_TILE;                                                         \
            }                                                                          \
            for (int r = 0; r < 6; r++) {                                              \
                rank_sort7_##TAG((const TYPE *)im->image[r] + x0, ring[r], w);         \
            }                                                                          \
            int head = 0;                                                              \
            int y = 0;                                                                 \
            for (; y + 1 < ysize; y += 2) {                                            \
                int s_n0 = (head + 6) % 8;                                             \
                int s_n1 = (head + 7) % 8;                                             \
                rank_sort7_##TAG((const TYPE *)im->image[y + 6] + x0, ring[s_n0], w);  \
                rank_sort7_##TAG((const TYPE *)im->image[y + 7] + x0, ring[s_n1], w);  \
                rank_joint2_core_7_##TAG(                                              \
                    ring[(head + 1) % 8],                                              \
                    ring[(head + 2) % 8],                                              \
                    ring[(head + 3) % 8],                                              \
                    ring[(head + 4) % 8],                                              \
                    ring[(head + 5) % 8],                                              \
                    ring[(head + 6) % 8],                                              \
                    core_out,                                                          \
                    w                                                                  \
                );                                                                     \
                rank_joint2_branch_7_##TAG(                                            \
                    core_out, ring[head], (TYPE *)imOut->image[y] + x0, w              \
                );                                                                     \
                rank_joint2_branch_7_##TAG(                                            \
                    core_out, ring[s_n1], (TYPE *)imOut->image[y + 1] + x0, w          \
                );                                                                     \
                head = (head + 2) % 8;                                                 \
            }                                                                          \
            if (y < ysize) {                                                           \
                int s_n0 = (head + 6) % 8;                                             \
                rank_sort7_##TAG((const TYPE *)im->image[y + 6] + x0, ring[s_n0], w);  \
                rank_med2d_7_##TAG(                                                    \
                    ring[(head + 0) % 8],                                              \
                    ring[(head + 1) % 8],                                              \
                    ring[(head + 2) % 8],                                              \
                    ring[(head + 3) % 8],                                              \
                    ring[(head + 4) % 8],                                              \
                    ring[(head + 5) % 8],                                              \
                    ring[(head + 6) % 8],                                              \
                    (TYPE *)imOut->image[y] + x0,                                      \
                    w                                                                  \
                );                                                                     \
            }                                                                          \
        }                                                                              \
    }                                                                                  \
    /* end of DEFINE_RANK_MEDIAN_KERNELS */

#endif
