CXXFLAGS ?= -O2 -Wall -Wextra
PREFIX ?= /usr/local

forge-egl-probe: egl_probe.cpp
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< $(LDFLAGS) -ldl -o $@

.PHONY: install
install: forge-egl-probe
	install -Dm755 $< "$(DESTDIR)$(PREFIX)/bin/$<"

# Evaluate the compiler target only for CPU builds. Rebuild on every
# invocation so a change of toolchain cannot reuse a different ABI.
ifneq ($(filter forge-cpu-probe install-cpu,$(MAKECMDGOALS)),)
CPU_TARGET := $(shell $(CXX) $(CPPFLAGS) $(CXXFLAGS) -dumpmachine)
CPU_FLAGS = -I../include $(CPPFLAGS) $(CXXFLAGS) -std=c++17 -fno-fast-math -fno-lto
.PHONY: forge-cpu-probe install-cpu
install-cpu: forge-cpu-probe
	install -Dm755 $< "$(DESTDIR)$(PREFIX)/bin/$<"

ifneq ($(filter x86_64-% amd64-%,$(CPU_TARGET)),)
forge-cpu-probe: cpu_probe.cpp
	$(CXX) $(CPU_FLAGS) -march=x86-64 -mtune=generic $< cpu.cpp $(LDFLAGS) -o $@
else
ifneq ($(filter aarch64-% arm64-%,$(CPU_TARGET)),)
CPU_ABI = aarch64
else ifneq ($(filter arm%,$(CPU_TARGET)),)
CPU_ABI = arm
else
$(error Unsupported CPU compiler target: $(CPU_TARGET))
endif

CPU_DIR = .cpu-build/$(CPU_ABI)
CPU_TESTS = fp32 fma32 fp64 fma64 integer fp16 dotprod
ifeq ($(CPU_ABI),aarch64)
BASE = -march=armv8-a
NEON = $(BASE)
FMA = $(BASE)
else
BASE = -march=armv7-a -mfpu=vfpv3-d16
NEON = -march=armv7-a -mfpu=neon
FMA = -march=armv7-a -mfpu=neon-vfpv4
ARM_FPU = -mfpu=neon-fp-armv8
endif
FLAGS_fp32 = $(NEON)
FLAGS_integer = $(NEON)
FLAGS_fma32 = $(FMA)
FLAGS_fp64 = $(NEON)
FLAGS_fma64 = $(FMA)
FLAGS_fp16 = -march=armv8.2-a+fp16 $(ARM_FPU)
FLAGS_dotprod = -march=armv8.2-a+dotprod $(ARM_FPU)
CPU_OBJECTS = $(addprefix $(CPU_DIR)/,$(addsuffix .o,$(CPU_TESTS)))

.PHONY: $(CPU_OBJECTS)
forge-cpu-probe: $(CPU_OBJECTS)
	$(CXX) $(CPU_FLAGS) $(BASE) -c arm_main.cpp -o $(CPU_DIR)/main.o
	$(CXX) $(CPU_FLAGS) $(BASE) cpu.cpp $(CPU_DIR)/main.o $(CPU_OBJECTS) $(EXT) $(LDFLAGS) -o forge-cpu-probe

OP = $(basename $(notdir $@))
$(CPU_OBJECTS):
	@mkdir -p $(CPU_DIR)
	@$(CXX) $(CPU_FLAGS) $(FLAGS_$(OP)) -DTEST=$(OP) -DTEST_$(OP) -c arm_instruction.cpp -o $@ || { \
	  echo "CPU test $(notdir $@) unavailable for $(CPU_TARGET), building stub" >&2; \
	  $(CXX) $(CPU_FLAGS) $(BASE) -DTEST=$(OP) -DSTUB -c arm_instruction.cpp -o $@; \
	}
endif
endif

# Comparative kernels use separate objects so ISA and vectorization flags
# cannot affect the dispatcher, reference calculation or scalar baseline.
ifneq ($(filter forge-cpu-benchmark install-cpu-benchmark,$(MAKECMDGOALS)),)
BENCH_TARGET := $(shell $(CXX) $(CPPFLAGS) $(CXXFLAGS) -dumpmachine)
BENCH_FLAGS = -I../include $(CPPFLAGS) $(CXXFLAGS) -std=c++17 -O3 -fno-lto -fno-fast-math -ffp-contract=off
ifneq ($(filter x86_64-% amd64-%,$(BENCH_TARGET)),)
BENCH_BASE = -march=x86-64 -mtune=generic
BENCH_SIMD = $(BENCH_BASE) -mavx2
BENCH_FMA = $(BENCH_BASE) -mavx -mfma
else ifneq ($(filter aarch64-% arm64-%,$(BENCH_TARGET)),)
BENCH_BASE = -march=armv8-a
BENCH_SIMD = $(BENCH_BASE)
BENCH_FMA = $(BENCH_BASE)
else ifneq ($(filter arm%,$(BENCH_TARGET)),)
BENCH_BASE = -march=armv7-a -mfpu=vfpv3-d16
BENCH_SIMD = -march=armv7-a -mfpu=neon
BENCH_FMA = -march=armv7-a -mfpu=neon-vfpv4
else
$(error Unsupported CPU benchmark target: $(BENCH_TARGET))
endif
BENCH_DIR = .cpu-build/benchmark
BENCH_SCALAR = $(BENCH_BASE) -fno-tree-vectorize -fno-tree-slp-vectorize
.PHONY: forge-cpu-benchmark install-cpu-benchmark
forge-cpu-benchmark:
	@mkdir -p $(BENCH_DIR)
	$(CXX) $(BENCH_FLAGS) $(BENCH_SCALAR) -DKERNEL=scalar -DFIXED=qscalar -DMATRIX=gscalar -DSCALAR -c benchmark_kernel.cpp -o $(BENCH_DIR)/scalar.o
	$(CXX) $(BENCH_FLAGS) $(BENCH_BASE) -DKERNEL=automatic -DFIXED=qauto -DMATRIX=gauto -c benchmark_kernel.cpp -o $(BENCH_DIR)/auto.o
	$(CXX) $(BENCH_FLAGS) $(BENCH_SIMD) -DKERNEL=simd -DSIMD -c benchmark_kernel.cpp -o $(BENCH_DIR)/simd.o
	$(CXX) $(BENCH_FLAGS) $(BENCH_FMA) -DKERNEL=fused -DFUSED -c benchmark_kernel.cpp -o $(BENCH_DIR)/fma.o
	$(CXX) $(BENCH_FLAGS) $(BENCH_SCALAR) -c benchmark_main.cpp -o $(BENCH_DIR)/main.o
	$(CXX) $(BENCH_FLAGS) $(BENCH_BASE) cpu.cpp $(addprefix $(BENCH_DIR)/,main.o scalar.o auto.o simd.o fma.o) $(EXT) $(LDFLAGS) -ldl -o $@

install-cpu-benchmark: forge-cpu-benchmark
	install -Dm755 $< "$(DESTDIR)$(PREFIX)/bin/$<"
endif

# Independent assembler support. Weak references remain null on old toolchains.
ifneq ($(filter aarch64-% arm64-%,$(CPU_TARGET) $(BENCH_TARGET)),)
EXT = $(addprefix .cpu-build/extended/,fcma.o sve.o sve2.o sme.o)
.PHONY: $(EXT)
$(EXT):
	@mkdir -p $(@D)
	@$(CXX) $(CPPFLAGS) -c $(basename $(notdir $@)).S -o $@ || { \
	  echo "Unavailable ISA object $@" >&2; \
	  $(CXX) $(CPPFLAGS) -x assembler -c /dev/null -o $@; \
	}
forge-cpu-probe forge-cpu-benchmark: $(EXT)
endif
