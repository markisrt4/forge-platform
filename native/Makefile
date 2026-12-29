CXXFLAGS ?= -O2 -Wall -Wextra
PREFIX ?= /usr/local

forge-egl-probe: egl_probe.cpp
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< $(LDFLAGS) -ldl -o $@

.PHONY: install
install: forge-egl-probe
	install -Dm755 $< "$(DESTDIR)$(PREFIX)/bin/$<"

# Independent x86-64 target. Keep the default graphics build and install unchanged.
forge-cpu-probe: cpu_probe.cpp
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 -march=x86-64 -mtune=generic $< $(LDFLAGS) -o $@

.PHONY: install-cpu
install-cpu: forge-cpu-probe
	install -Dm755 $< "$(DESTDIR)$(PREFIX)/bin/$<"
