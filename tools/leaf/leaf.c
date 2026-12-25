/* Сеть, которая узнаёт лист (tools/leaf/net.py), для телефона. Память одна и заранее известна, библиотек нет.
   Точки лежат подряд каналами (NHWC), выходные каналы идут восьмёрками.
   Сборка: python tools/leaf/export.py */
#include <wasm_simd128.h>
typedef v128_t V;
#define L wasm_v128_load
#define S wasm_v128_store
static float weights[180000], input[192 * 256 * 3], arena[3400000], pad[200 * 264 * 64], out[48 * 64 * 8 + 8];
static const float *w; static float *top;
__attribute__((export_name("weights"))) float *get_weights(void) { return weights; }
__attribute__((export_name("input"))) float *get_input(void) { return input; }

typedef struct { float *p; int w, h, c; } T;
static T make(int wd, int h, int c) { T t = {top, wd, h, c}; top += (long)wd * h * c; return t; }

/* n точек по in чисел → по out; веса [out/8][in][8], затем сдвиги */
static void point(const float *x, int in, float *y, int o, int n, int relu) {
  const float *bias = w + (long)in * o; V zero = wasm_f32x4_splat(relu ? 0 : -1e30f);
  for (int b = 0; b < o; b += 8) {
    const float *k = w + (long)b * in; V b0 = L(bias + b), b1 = L(bias + b + 4); int i = 0;
    for (; i + 4 <= n; i += 4) {
      const float *p = x + (long)i * in; const float *q = k; float *r = y + (long)i * o + b;
      V a0 = b0, a1 = b1, c0 = b0, c1 = b1, d0 = b0, d1 = b1, e0 = b0, e1 = b1;
      for (int j = 0; j < in; j++, q += 8) {
        V u = L(q), v = L(q + 4), s = wasm_v128_load32_splat(p + j), t = wasm_v128_load32_splat(p + in + j);
        a0 = wasm_f32x4_add(a0, wasm_f32x4_mul(u, s)); a1 = wasm_f32x4_add(a1, wasm_f32x4_mul(v, s));
        c0 = wasm_f32x4_add(c0, wasm_f32x4_mul(u, t)); c1 = wasm_f32x4_add(c1, wasm_f32x4_mul(v, t));
        s = wasm_v128_load32_splat(p + 2 * in + j); t = wasm_v128_load32_splat(p + 3 * in + j);
        d0 = wasm_f32x4_add(d0, wasm_f32x4_mul(u, s)); d1 = wasm_f32x4_add(d1, wasm_f32x4_mul(v, s));
        e0 = wasm_f32x4_add(e0, wasm_f32x4_mul(u, t)); e1 = wasm_f32x4_add(e1, wasm_f32x4_mul(v, t));
      }
      S(r, wasm_f32x4_max(a0, zero)); S(r + 4, wasm_f32x4_max(a1, zero)); r += o; S(r, wasm_f32x4_max(c0, zero)); S(r + 4, wasm_f32x4_max(c1, zero)); r += o;
      S(r, wasm_f32x4_max(d0, zero)); S(r + 4, wasm_f32x4_max(d1, zero)); r += o; S(r, wasm_f32x4_max(e0, zero)); S(r + 4, wasm_f32x4_max(e1, zero));
    }
    for (; i < n; i++) {
      const float *p = x + (long)i * in, *q = k; V a0 = b0, a1 = b1;
      for (int j = 0; j < in; j++, q += 8) { V s = wasm_v128_load32_splat(p + j); a0 = wasm_f32x4_add(a0, wasm_f32x4_mul(L(q), s)); a1 = wasm_f32x4_add(a1, wasm_f32x4_mul(L(q + 4), s)); }
      S(y + (long)i * o + b, wasm_f32x4_max(a0, zero)); S(y + (long)i * o + b + 4, wasm_f32x4_max(a1, zero));
    }
  }
  w = bias + o;
}
static T one(T x, int o, int relu) { T y = make(x.w, x.h, o); point(x.p, x.c, y.p, o, x.w * x.h, relu); return y; }

static const float *edged(T x, int r) {      /* поля из нулей вокруг картинки */
  int wd = x.w + 2 * r, h = x.h + 2 * r; long n = (long)wd * h * x.c;
  for (long i = 0; i < n; i++) pad[i] = 0;
  for (int j = 0; j < x.h; j++) __builtin_memcpy(pad + ((long)(j + r) * wd + r) * x.c, x.p + (long)j * x.w * x.c, sizeof(float) * x.w * x.c);
  return pad;
}
/* каждый канал сам по себе; веса [k*k][c], затем сдвиги */
static T deep(T x, int k, int step) {
  int r = k / 2, wd = x.w + 2 * r, c = x.c; const float *p = edged(x, r), *bias = w + (long)k * k * c; V zero = wasm_f32x4_splat(0);
  T y = make(x.w / step, x.h / step, c); float *o = y.p;
  for (int j = 0; j < y.h; j++) for (int i = 0; i < y.w; i++, o += c) {
    const float *at = p + ((long)j * step * wd + i * step) * c;
    for (int b = 0; b < c; b += 8) {
      V s = L(bias + b), t = L(bias + b + 4); const float *q = w + b;
      for (int v = 0; v < k; v++) { const float *a = at + (long)v * wd * c + b;
        for (int u = 0; u < k; u++, a += c, q += c) { s = wasm_f32x4_add(s, wasm_f32x4_mul(L(q), L(a))); t = wasm_f32x4_add(t, wasm_f32x4_mul(L(q + 4), L(a + 4))); } }
      S(o + b, wasm_f32x4_max(s, zero)); S(o + b + 4, wasm_f32x4_max(t, zero));
    }
  }
  w = bias + c; return y;
}
static void plus(T x, T y) { long n = (long)x.w * x.h * x.c; for (long i = 0; i < n; i += 4) S(x.p + i, wasm_f32x4_add(L(x.p + i), L(y.p + i))); }
static T sep(T x, int o, int step, int k) { T y = one(deep(x, k, step), o, 1); if (x.c == o && step == 1) plus(y, x); return y; }
static T twice(T x) {
  T y = make(x.w * 2, x.h * 2, x.c);
  for (int j = 0; j < y.h; j++) for (int i = 0; i < y.w; i++) __builtin_memcpy(y.p + ((long)j * y.w + i) * x.c, x.p + ((long)(j / 2) * x.w + i / 2) * x.c, sizeof(float) * x.c);
  return y;
}
__attribute__((export_name("run"))) float *run(void) {
  w = weights; top = arena; T x = {input, 192, 256, 3};
  const float *p = edged(x, 1); T cols = make(96, 128, 27); float *q = cols.p;      /* первый слой: 27 чисел вокруг точки */
  for (int j = 0; j < 128; j++) for (int i = 0; i < 96; i++) for (int v = 0; v < 3; v++, q += 9) __builtin_memcpy(q, p + ((long)(j * 2 + v) * 194 + i * 2) * 3, 36);
  T s = one(cols, 16, 1);
  T a = sep(sep(s, 32, 2, 3), 32, 1, 3), b = sep(sep(sep(a, 64, 2, 3), 64, 1, 3), 64, 1, 3);
  T c = sep(sep(sep(b, 112, 2, 3), 112, 1, 5), 112, 1, 5), d = sep(sep(sep(c, 144, 2, 3), 144, 1, 5), 144, 1, 5);
  T u = twice(one(d, 64, 0)); plus(u, one(c, 64, 0)); u = sep(u, 48, 1, 5);
  u = twice(u); plus(u, one(b, 48, 0)); u = sep(u, 40, 1, 5);
  u = twice(u); plus(u, one(a, 40, 0)); u = sep(sep(u, 40, 1, 5), 40, 1, 5);
  T m = one(u, 8, 0); __builtin_memcpy(out, m.p, sizeof(float) * 48 * 64 * 8);
  for (int k = 0; k < 2; k++) { float sum = w[288 + k]; for (int j = 0; j < 144; j++) { float mean = 0; for (int i = 0; i < 48; i++) mean += d.p[i * 144 + j]; sum += mean / 48 * w[k * 144 + j]; } out[48 * 64 * 8 + k] = sum; }
  return out;
}
