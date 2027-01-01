// Общая память между LOVI и камерой. Пишет один (LOVI), читают все программы, открывшие камеру.
// Заголовок 32 байта: метка, ширина, высота, номер (нечётный — кадр пишут прямо сейчас), GetTickCount записи.
// Дальше точки: синий, зелёный, красный, строки сверху вниз без отступов. Разбор тот же в lovi/phonecam/vcam.py.
#pragma once
#include <windows.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define CAM_MAGIC 0x4d41434cu            // "LCAM"
#define CAM_MAX_W 1920
#define CAM_MAX_H 1920
#define CAM_PIXELS (1920 * 1080 * 3)
#define CAM_SIZE (32 + CAM_PIXELS)
#define CAM_NAME L"Local\\LOVICamera1"
#define CAM_STALE 2000                   // мс без новых кадров — показываем заставку

struct CamHead { uint32_t magic, width, height, seq, tick, spare[3]; };

class Source {
    HANDLE map = NULL;
    const BYTE *view = NULL;
    BYTE *frame = NULL;
    int width = 0, height = 0;
    uint32_t seen = 0, tick = 0;

    void read() {
        if (!view || !frame) return;
        const volatile CamHead *head = (const volatile CamHead *)view;
        for (int attempt = 0; attempt < 3; attempt++) {
            uint32_t seq = head->seq, w = head->width, h = head->height, when = head->tick;
            if (head->magic != CAM_MAGIC || (seq & 1) || !w || !h || w > CAM_MAX_W || h > CAM_MAX_H || (uint64_t)w * h * 3 > CAM_PIXELS) return;
            if (seq == seen) return;
            memcpy(frame, view + 32, (size_t)w * h * 3);
            MemoryBarrier();
            if (head->seq == seq) { seen = seq; width = w; height = h; tick = when; return; }
        }
    }

public:
    Source() {
        map = CreateFileMappingW(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, CAM_SIZE, CAM_NAME);
        if (map) view = (const BYTE *)MapViewOfFile(map, FILE_MAP_READ, 0, 0, 0);
        frame = (BYTE *)malloc(CAM_PIXELS);
    }
    ~Source() {
        if (view) UnmapViewOfFile(view);
        if (map) CloseHandle(map);
        free(frame);
    }

    // Точка заставки (пока кадров нет): тёмный фон и спокойное кольцо посередине
    static void idle(int x, int y, int w, int h, int &b, int &g, int &r) {
        long long dx = x - w / 2, dy = y - h / 2, dist = dx * dx + dy * dy, outer = h / 9, inner = h / 11;
        if (dist <= outer * outer && dist >= inner * inner) { b = 255; g = 146; r = 148; }
        else { b = 24; g = 22; r = 23; }
    }

    // Вписать кадр в окно нужного размера с чёрными полями и отдать в RGB24 (снизу вверх) или YUY2
    void draw(BYTE *out, int w, int h, bool yuy2) {
        read();
        bool live = width && (uint32_t)(GetTickCount() - tick) < CAM_STALE;
        int fw = w, fh = h;
        if (live) {
            if ((long long)width * h >= (long long)height * w) fh = (int)((long long)w * height / width);
            else fw = (int)((long long)h * width / height);
            if (fw < 1) fw = 1;
            if (fh < 1) fh = 1;
        }
        int left = (w - fw) / 2, top = (h - fh) / 2;
        static thread_local int column[CAM_MAX_W];
        if (live)
            for (int x = 0; x < fw; x++) column[x] = (int)((long long)x * width / fw) * 3;
        for (int y = 0; y < h; y++) {
            const BYTE *row = NULL;
            if (live && y >= top && y < top + fh) row = frame + (size_t)((long long)(y - top) * height / fh) * width * 3;
            BYTE *line = out + (size_t)(yuy2 ? y : h - 1 - y) * w * (yuy2 ? 2 : 3);
            int pb = 0, pg = 0, pr = 0;
            for (int x = 0; x < w; x++) {
                int b = 0, g = 0, r = 0;
                if (!live) idle(x, y, w, h, b, g, r);
                else if (row && x >= left && x < left + fw) { const BYTE *s = row + column[x - left]; b = s[0]; g = s[1]; r = s[2]; }
                if (!yuy2) { line[x * 3] = (BYTE)b; line[x * 3 + 1] = (BYTE)g; line[x * 3 + 2] = (BYTE)r; continue; }
                // BT.601, обычный телевизионный диапазон
                line[x * 2] = (BYTE)(((66 * r + 129 * g + 25 * b + 128) >> 8) + 16);
                if (x & 1) {
                    int mb = (pb + b) / 2, mg = (pg + g) / 2, mr = (pr + r) / 2;
                    line[x * 2 - 1] = (BYTE)(((-38 * mr - 74 * mg + 112 * mb + 128) >> 8) + 128);
                    line[x * 2 + 1] = (BYTE)(((112 * mr - 94 * mg - 18 * mb + 128) >> 8) + 128);
                }
                pb = b; pg = g; pr = r;
            }
        }
    }
};
