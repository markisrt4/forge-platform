//! @file benchmark_main.cpp
//! @brief Baseline-only dispatcher, exact reference and monotonic trial timer.
#include "extended.h"
#include <dlfcn.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#if defined(__arm__) || defined(__aarch64__)
#include <sys/auxv.h>
#endif

using Kernel = void(char, int, const float *, const float *, float *);
extern Kernel scalar, automatic, simd, fused;

#if defined(__x86_64__)
constexpr const char *abi = "x86_64", *vector_name = "avx2";
#elif defined(__aarch64__)
constexpr const char *abi = "aarch64", *vector_name = "neon";
#elif defined(__arm__)
constexpr const char *abi = "arm", *vector_name = "neon";
#else
#error Unsupported benchmark ABI
#endif

//! @brief Recheck execution state in this child before entering a specialized object.
static bool enabled(bool fma) {
#if defined(__x86_64__)
    return __builtin_cpu_supports("avx") &&
           (fma ? __builtin_cpu_supports("fma") : __builtin_cpu_supports("avx2"));
#elif defined(__aarch64__)
    (void)fma;
    return (getauxval(AT_HWCAP) & 3u) == 3u;
#else
    const unsigned need = (1u << 6) | (1u << 12) | (fma ? 1u << 16 : 0);
    return (getauxval(AT_HWCAP) & need) == need;
#endif
}

static int number(const char *value, int limit) {
    char *end;
    long n = strtol(value, &end, 10);
    return *end || n < 1 || n > limit ? 0 : static_cast<int>(n);
}

//! @brief Restrict this child to one inherited CPU before any library startup.
static int requested_cpu = -1;

static bool pinned() {
    if (requested_cpu < 0) return true;
    cpu_set_t current;
    CPU_ZERO(&current);
    return sched_getaffinity(0, sizeof(current), &current) == 0 &&
           CPU_COUNT(&current) == 1 && CPU_ISSET(requested_cpu, &current);
}

static bool pin(const char *value) {
    char *end;
    long cpu = strtol(value, &end, 10);
    if (end == value || *end || cpu < 0 || cpu >= CPU_SETSIZE) return false;
    cpu_set_t mask;
    CPU_ZERO(&mask);
    if (sched_getaffinity(0, sizeof(mask), &mask) || !CPU_ISSET(static_cast<size_t>(cpu), &mask)) return false;
    CPU_ZERO(&mask);
    CPU_SET(static_cast<size_t>(cpu), &mask);
    requested_cpu = static_cast<int>(cpu);
    return sched_setaffinity(0, sizeof(mask), &mask) == 0 && pinned();
}

//! @brief Force a libc call on every pass, including identical repeated copies.
static void libc_copy(char, int n, const float *a, const float *, float *out) {
    static void *(*volatile copy)(void *, const void *, size_t) = &memcpy;
    copy(out, a, n*sizeof(float));
}

static int64_t now_ns() {
    timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return -1;
    return int64_t(ts.tv_sec)*1000000000 + ts.tv_nsec;
}

//! @brief Compare all lanes using independent integer numerators in units of 1/16.
static bool parity(char op, int n, const float *out) {
    for (int i = 0; i < n; i += 2) {
        int x = i%31-15, y = (i+1)%31-15, u = i%23-11, v = (i+1)%23-11;
        int re = op == 'c' ? x*u-y*v : op == 'm' ? 4*x : x*(u+4);
        int im = op == 'c' ? x*v+y*u : op == 'm' ? 4*y : y*(v+4);
        if (out[i] != re/16.f || out[i+1] != im/16.f) return false;
    }
    return true;
}


using Fixed = void(int,const int16_t*,const int16_t*,int16_t*);
using Matrix = void(int,const float*,const float*,float*);
extern Fixed qscalar, qauto;
extern Matrix gscalar, gauto;
extern Extended empty_call;
using Gemm = void(int,int,int,int,int,int,float,const float*,int,const float*,int,float,float*,int);

using ThreadCount = int();
//! @brief Only the standard 32-bit CBLAS integer interface is supported.
//! @param threads Optional read-only getter resolved from the same library handle.
static Gemm *openblas(ThreadCount *&threads) {
    void *lib = dlopen("libopenblas.so.0", RTLD_NOW|RTLD_LOCAL);
    if (!lib) lib = dlopen("libopenblas.so", RTLD_NOW|RTLD_LOCAL);
    if (!lib) return nullptr;
    auto config = reinterpret_cast<char *(*)()>(dlsym(lib,"openblas_get_config"));
    const char *version = config ? config() : nullptr;
    if (!version || !strstr(version,"OpenBLAS") || strstr(version,"USE64BITINT")) return nullptr;
    threads = reinterpret_cast<ThreadCount *>(dlsym(lib,"openblas_get_num_threads"));
    return reinterpret_cast<Gemm *>(dlsym(lib,"cblas_sgemm"));
}

//! @brief Same timing and parity boundary for all new workloads.
static int advanced(char op, const char *name, int n, int passes, int warmups) {
    bool base = !strcmp(name,"scalar"), automatic_case = !strcmp(name,"auto");
    bool fixed = op == 'f', matrix = op == 'g', transition = op == 't';
    if (matrix && n > 256) return 2;
    int vl = 0;
    Extended *fn = nullptr;
#ifdef __aarch64__
    bool missing = false;
    fn = resolve(op, name, vl, missing);
    if (missing) return 6;
#endif
    ThreadCount *threads = nullptr;
    Gemm *blas = matrix && !strcmp(name,"openblas") ? openblas(threads) : nullptr;
    if (!pinned()) return 7;
    if (transition && base) fn = empty_call;
    if (!fn && !blas && !((fixed || matrix) && (base || automatic_case))) return 3;
    const int count = matrix ? n*n : transition ? 1 : n;
    const size_t bytes = count*(fixed ? sizeof(int16_t) : sizeof(float));
    void *data = calloc(3,bytes);
    if (!data) return 4;
    void *second = static_cast<char *>(data)+bytes;
    void *dest = static_cast<char *>(second)+bytes;
    auto a = static_cast<float *>(data), b = static_cast<float *>(second);
    auto out = static_cast<float *>(dest);
    auto x = static_cast<int16_t *>(data), y = static_cast<int16_t *>(second);
    auto q = static_cast<int16_t *>(dest);
    for (int i=0; i<count; ++i) {
        if (fixed) {
            x[i] = int((i*17389u)&65535)-32768;
            y[i] = int((i*9511u)&65535)-32768;
        } else {
            a[i] = (i%31-15)/4.f;
            b[i] = (i%23-11)/4.f;
        }
    }
    auto run = [&] {
        if (transition) {
            for (int i=0; i<n; ++i) fn(0,nullptr,nullptr,nullptr);
        } else if (fn) fn(n,data,second,dest);
        else if (blas) blas(101,112,111,n,n,n,1,a,n,b,n,0,out,n);
        else if (fixed) (base ? qscalar : qauto)(n,x,y,q);
        else (base ? gscalar : gauto)(n,a,b,out);
    };
    auto check = [&] {
        if (transition) return true;
        if (!fixed && !matrix) return parity(op,n,out);
        for (int i=0; i<count; ++i) {
            if (fixed) {
                int product = x[i]*y[i]+16384;
                int expected = product/32768 - (product%32768 < 0);
                if (q[i] != (expected == 32768 ? 32767 : expected)) return false;
            } else {
                double sum = 0;
                for (int k=0; k<n; ++k) sum += double(a[k*n+i/n])*b[k*n+i%n];
                if (out[i] != sum) return false;
            }
        }
        return true;
    };
    for (int i=0; i<warmups; ++i) run();
    if (!check()) return 5;
    memset(dest,0xff,bytes);
    if (!pinned()) return 7;
    int64_t start = now_ns();
    for (int i=0; i<passes; ++i) run();
    int64_t end = now_ns();
    if (!check()) return 5;
    free(data);
    if (start < 0 || end <= start) return 4;
    if (!pinned()) return 7;
    printf("forge-bench-v1 %s %c %s %d %d %d pass %lld",abi,op,name,n,passes,warmups,
           (long long)(end-start));
    if (vl) printf(" vl=%d",vl);
    if (threads) {
        const int count = threads();
        if (count > 0) printf(" threads=%d", count);
    }
    if (requested_cpu >= 0) printf(" cpu=%d", requested_cpu);
    putchar('\n');
    return 0;
}

int main(int argc, char **argv) {
    if ((argc != 7 && argc != 8) || strcmp(abi, argv[1]) || strlen(argv[2]) != 1) return 2;
    if (argc == 8 && !pin(argv[7])) return 7;
    const char op = argv[2][0];
    const int n = number(argv[4], 8388608), passes = number(argv[5], 256);
    const int warmups = number(argv[6], 16);
    if (!op || !strchr("rcmfgt", op) || !n || n%8 || !passes || !warmups) return 2;
    if (strchr("fgt",op) || !strcmp(argv[3],"sve") || !strcmp(argv[3],"fcma"))
        return advanced(op,argv[3],n,passes,warmups);
    Kernel *kernel;
    if (!strcmp(argv[3], "scalar")) kernel = scalar;
    else if (!strcmp(argv[3], "auto")) kernel = automatic;
    else if (op == 'm' && !strcmp(argv[3], "memcpy")) kernel = libc_copy;
    else if (op != 'm' && !strcmp(argv[3], vector_name)) kernel = simd;
    else if (op == 'r' && !strcmp(argv[3], "fma")) kernel = fused;
    else return 2;
    if ((kernel == simd || kernel == fused) && !enabled(kernel == fused)) return 3;

    float *a = static_cast<float *>(calloc(3*n, sizeof(float)));
    if (!a) return 4;
    float *b = a+n, *out = b+n;
    for (int i = 0; i < n; ++i) {
        a[i] = (i%31-15)/4.f;
        b[i] = (i%23-11)/4.f;
    }
    for (int j = 0; j < warmups; ++j) kernel(op, n, a, b, out);
    if (!parity(op, n, out)) return 5;
    memset(out, 0xff, n*sizeof(float));
    if (!pinned()) return 7;
    const int64_t start = now_ns();
    for (int j = 0; j < passes; ++j) kernel(op, n, a, b, out);
    const int64_t end = now_ns();
    if (!parity(op, n, out)) return 5;
    free(a);
    if (start < 0 || end <= start) return 4;
    if (!pinned()) return 7;
    printf("forge-bench-v1 %s %c %s %d %d %d pass %lld",
           abi, op, argv[3], n, passes, warmups, (long long)(end-start));
    if (requested_cpu >= 0) printf(" cpu=%d", requested_cpu);
    putchar('\n');
    return 0;
}
