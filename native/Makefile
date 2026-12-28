CXXFLAGS ?= -O2 -Wall -Wextra
PREFIX ?= /usr/local

forge-egl-probe: egl_probe.cpp
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -std=c++17 $< $(LDFLAGS) -ldl -o $@

.PHONY: install
install: forge-egl-probe
	install -Dm755 $< "$(DESTDIR)$(PREFIX)/bin/$<"
