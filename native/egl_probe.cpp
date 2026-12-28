//! @file egl_probe.cpp
//! @brief One isolated EGL qualification per process. No graphics link dependencies.
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl3.h>
#include <dlfcn.h>
#include <poll.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>

namespace {
using std::string;
using Clock = std::chrono::steady_clock;

struct Failure {
    string status, reason;
};

//! @brief Escape driver strings and limit diagnostic size.
string quote(const string &value) {
    string out = "\"";
    for (unsigned char c : value.substr(0, 8192)) {
        if (c == '"' || c == '\\') out += '\\';
        if (c >= 32) out += char(c);
        else {
            char escape[7];
            std::snprintf(escape, sizeof escape, "\\u%04x", unsigned(c));
            out += escape;
        }
    }
    return out + '"';
}

string strings(const std::vector<string> &values) {
    string result = "[";
    for (const auto &v : values) {
        if (result.size() > 1) result += ',';
        result += quote(v);
    }
    return result + ']';
}

string hexcode(unsigned code) {
    std::ostringstream out;
    out << "0x" << std::hex << code;
    return out.str();
}

bool has(const string &extensions, const string &name) {
    return (" " + extensions + " ").find(" " + name + " ") != string::npos;
}

double elapsed(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

#define EGL_FUNCTIONS(X) \
    X(eglGetProcAddress) X(eglGetError) X(eglQueryString) X(eglInitialize) \
    X(eglBindAPI) X(eglChooseConfig) X(eglCreateContext) X(eglMakeCurrent) \
    X(eglDestroyContext) X(eglTerminate) X(eglReleaseThread)
#define GL_FUNCTIONS(X) \
    X(glGetString) X(glGetIntegerv) X(glGetError) X(glCreateShader) X(glShaderSource) \
    X(glCompileShader) X(glGetShaderiv) X(glGetShaderInfoLog) X(glCreateProgram) \
    X(glAttachShader) X(glLinkProgram) X(glGetProgramiv) X(glGetProgramInfoLog) \
    X(glGenTextures) X(glBindTexture) X(glTexImage2D) X(glTexParameteri) \
    X(glGenFramebuffers) X(glBindFramebuffer) X(glFramebufferTexture2D) \
    X(glCheckFramebufferStatus) X(glGenVertexArrays) X(glBindVertexArray) \
    X(glViewport) X(glClearColor) X(glClear) X(glUseProgram) X(glDrawArrays) \
    X(glReadPixels) X(glDeleteVertexArrays) X(glDeleteFramebuffers) \
    X(glDeleteTextures) X(glDeleteProgram) X(glDeleteShader)

//! @brief Own the complete lifetime of a single selected EGL display and context.
struct Probe {
    string api, platform, requested, status = "failed", stage, reason;
    string extensions, identity, vendor, renderer, version, glsl, framebuffer;
    std::vector<string> devices, passed;
    int index = -1, observed = -1, major = 0, minor = 0;
    double init_ms = 0, render_ms = 0;
    std::array<GLubyte, 4> pixel{};
    void *library = nullptr, *client = nullptr;
    EGLDisplay display = EGL_NO_DISPLAY;
    EGLContext context = EGL_NO_CONTEXT;
    bool current = false, initialized = false;
    GLuint vertex = 0, fragment = 0, program = 0, texture = 0, fbo = 0, vao = 0;
#define DECLARE(f) decltype(&::f) f = nullptr;
    EGL_FUNCTIONS(DECLARE)
    GL_FUNCTIONS(DECLARE)
#undef DECLARE

    void next(const string &name) {
        if (!stage.empty()) passed.push_back(stage);
        stage = name;
    }

    void require(bool ok, const string &action) {
        if (!ok) throw Failure{"failed", action + " EGL error " + hexcode(eglGetError())};
    }

    void check() {
        GLenum error = glGetError();
        if (error != GL_NO_ERROR) throw Failure{"failed", "GL error " + hexcode(error)};
    }

    template<class T> T resolve(const char *name) {
        auto ptr = reinterpret_cast<T>(eglGetProcAddress(name));
        if (!ptr && client) ptr = reinterpret_cast<T>(dlsym(client, name));
        if (!ptr) throw Failure{"unsupported", string("Missing entry point ") + name};
        return ptr;
    }

    void select_display() {
        next("library");
        library = dlopen("libEGL.so.1", RTLD_NOW | RTLD_LOCAL);
        if (!library) library = dlopen("libEGL.so", RTLD_NOW | RTLD_LOCAL);
        if (!library) throw Failure{"unavailable", dlerror()};
#define LOAD_EGL(f) \
        f = reinterpret_cast<decltype(f)>(dlsym(library, #f)); \
        if (!f) throw Failure{"unavailable", "Missing " #f};
        EGL_FUNCTIONS(LOAD_EGL)
#undef LOAD_EGL
        next("extensions");
        if (auto text = eglQueryString(EGL_NO_DISPLAY, EGL_EXTENSIONS)) extensions = text;
        if (!has(extensions, "EGL_EXT_platform_base"))
            throw Failure{"unsupported", "Requires EGL_EXT_platform_base"};
        auto platform_display = resolve<PFNEGLGETPLATFORMDISPLAYEXTPROC>("eglGetPlatformDisplayEXT");
        next("selection");
        EGLDeviceEXT selected = nullptr;
        if (platform == "device") {
            if (!has(extensions, "EGL_EXT_platform_device") ||
                !(has(extensions, "EGL_EXT_device_base") ||
                  (has(extensions, "EGL_EXT_device_enumeration") &&
                   has(extensions, "EGL_EXT_device_query"))))
                throw Failure{"unsupported", "Requires EGL platform-device, enumeration and query extensions"};
            auto enumerate = resolve<PFNEGLQUERYDEVICESEXTPROC>("eglQueryDevicesEXT");
            auto query = resolve<PFNEGLQUERYDEVICESTRINGEXTPROC>("eglQueryDeviceStringEXT");
            EGLint count = 0;
            require(enumerate(0, nullptr, &count), "Count EGL devices");
            if (count <= 0) throw Failure{"unavailable", "No EGL devices enumerated"};
            if (count > 256) throw Failure{"failed", "EGL device count exceeds 256"};
            std::vector<EGLDeviceEXT> handles(count);
            require(enumerate(count, handles.data(), &count), "Enumerate EGL devices");
            for (int i = 0; i < count; ++i) {
                auto device = handles.at(i);
                auto ext = query(device, EGL_EXTENSIONS);
                string caps = ext ? ext : "";
                string label;
                if (has(caps, "EGL_EXT_device_drm_render_node"))
                    if (auto node = query(device, 0x3377)) label = node;
                if (label.empty() && has(caps, "EGL_EXT_device_drm"))
                    if (auto node = query(device, 0x3233)) label = node;
                if (has(caps, "EGL_EXT_device_query_name"))
                    if (auto name = query(device, 0x335F)) label += (label.empty() ? "" : " ") + string(name);
                if (has(caps, "EGL_MESA_device_software")) label += " software";
                devices.push_back(label.empty() ? "unknown" : label);
            }
            if (index >= count) throw Failure{"invalid", "Device index outside this enumeration"};
            selected = handles.at(index);
            display = platform_display(EGL_PLATFORM_DEVICE_EXT, selected, nullptr);
        } else {
            if (!has(extensions, "EGL_MESA_platform_surfaceless"))
                throw Failure{"unsupported", "Requires EGL_MESA_platform_surfaceless"};
            display = platform_display(EGL_PLATFORM_SURFACELESS_MESA, nullptr, nullptr);
        }
        require(display != EGL_NO_DISPLAY, "Open requested platform display");
        next("initialize");
        require(eglInitialize(display, nullptr, nullptr), "Initialize selected display");
        initialized = true;
        if (selected) {
            auto query = resolve<PFNEGLQUERYDISPLAYATTRIBEXTPROC>("eglQueryDisplayAttribEXT");
            EGLAttrib actual = 0;
            require(query(display, EGL_DEVICE_EXT, &actual), "Query display device");
            if (reinterpret_cast<EGLDeviceEXT>(actual) != selected)
                throw Failure{"failed", "Display device differs from requested EGL device"};
            observed = index;
            identity = devices.at(index);
        }
    }

    void create_context() {
        next("context");
        bool es = api == "gles";
        const char *text = eglQueryString(display, EGL_EXTENSIONS);
        string caps = text ? text : "";
        if (!has(caps, "EGL_KHR_surfaceless_context"))
            throw Failure{"unsupported", "Requires EGL_KHR_surfaceless_context"};
        if (!eglBindAPI(es ? EGL_OPENGL_ES_API : EGL_OPENGL_API))
            throw Failure{"unsupported", "Cannot bind requested client API"};
        EGLConfig config = nullptr;
        if (!has(caps, "EGL_KHR_no_config_context")) {
            EGLint attrs[] = {EGL_SURFACE_TYPE, 0, EGL_RENDERABLE_TYPE,
                              es ? EGL_OPENGL_ES3_BIT_KHR : EGL_OPENGL_BIT, EGL_NONE};
            EGLint count = 0;
            require(eglChooseConfig(display, attrs, &config, 1, &count), "Choose EGL config");
            if (!count) throw Failure{"unsupported", "No matching EGL configuration"};
        }
        EGLint desktop[] = {EGL_CONTEXT_MAJOR_VERSION_KHR, 3, EGL_CONTEXT_MINOR_VERSION_KHR, 3,
                            EGL_CONTEXT_OPENGL_PROFILE_MASK_KHR, EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT_KHR,
                            EGL_NONE};
        EGLint mobile[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
        context = eglCreateContext(display, config, EGL_NO_CONTEXT, es ? mobile : desktop);
        require(context != EGL_NO_CONTEXT, "Create " + api + " " + requested);
        require(eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, context), "Make current");
        current = true;
        next("identity");
        client = dlopen(es ? "libGLESv2.so.2" : "libGL.so.1", RTLD_NOW | RTLD_LOCAL);
        if (!client) client = dlopen(es ? "libGLESv2.so" : "libGL.so", RTLD_NOW | RTLD_LOCAL);
#define LOAD_GL(f) f = resolve<decltype(f)>(#f);
        GL_FUNCTIONS(LOAD_GL)
#undef LOAD_GL
        auto read = [&](GLenum field) -> string {
            auto value = glGetString(field);
            if (!value || !*value) throw Failure{"failed", "Missing GL identity " + hexcode(field)};
            return reinterpret_cast<const char *>(value);
        };
        vendor = read(GL_VENDOR);
        renderer = read(GL_RENDERER);
        version = read(GL_VERSION);
        glsl = read(GL_SHADING_LANGUAGE_VERSION);
        glGetIntegerv(GL_MAJOR_VERSION, &major);
        glGetIntegerv(GL_MINOR_VERSION, &minor);
        check();
        if ((version.find("OpenGL ES") == 0) != es || major < 3 || (!es && major == 3 && minor < 3))
            throw Failure{"unsupported", "Observed API or version does not meet request"};
    }

    void compile(GLuint &shader, GLenum kind, const char *source) {
        shader = glCreateShader(kind);
        const char *parts[] = {api == "gles" ? "#version 300 es\nprecision highp float;\n"
                                             : "#version 330 core\n", source};
        glShaderSource(shader, 2, parts, nullptr);
        glCompileShader(shader);
        GLint ok = 0;
        glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
        check();
        if (!ok) {
            char log[2048]{};
            glGetShaderInfoLog(shader, sizeof log, nullptr, log);
            throw Failure{"failed", string("Shader compilation failed: ") + log};
        }
    }

    void draw() {
        next("vertex_shader");
        compile(vertex, GL_VERTEX_SHADER, R"(
            void main() {
                vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
                gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
            })");
        next("fragment_shader");
        compile(fragment, GL_FRAGMENT_SHADER, R"(
            out vec4 color;
            void main() { color = vec4(0.25, 0.5, 0.75, 1.0); })");
        next("link");
        program = glCreateProgram();
        glAttachShader(program, vertex);
        glAttachShader(program, fragment);
        glLinkProgram(program);
        GLint ok = 0;
        glGetProgramiv(program, GL_LINK_STATUS, &ok);
        check();
        if (!ok) {
            char log[2048]{};
            glGetProgramInfoLog(program, sizeof log, nullptr, log);
            throw Failure{"failed", string("Program link failed: ") + log};
        }
        next("texture");
        glGenTextures(1, &texture);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, 4, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
        check();
        next("framebuffer");
        glGenFramebuffers(1, &fbo);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, texture, 0);
        auto code = glCheckFramebufferStatus(GL_FRAMEBUFFER);
        framebuffer = hexcode(code);
        check();
        if (!fbo || code != GL_FRAMEBUFFER_COMPLETE)
            throw Failure{"failed", "Incomplete RGBA8 framebuffer " + framebuffer};
        next("draw");
        glViewport(0, 0, 4, 4);
        glClearColor(0, 0, 0, 0);
        glClear(GL_COLOR_BUFFER_BIT);
        glGenVertexArrays(1, &vao);
        glBindVertexArray(vao);
        glUseProgram(program);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        check();
        next("readback");
        glReadPixels(2, 2, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel.data());
        check();
        next("pixel");
        constexpr int expected[] = {64, 128, 191, 255};
        for (int i = 0; i < 4; ++i)
            if (std::abs(int(pixel[i]) - expected[i]) > 2)
                throw Failure{"failed", "Expected RGBA [64,128,191,255] within two levels"};
    }

    bool release() {
        bool ok = true;
        if (current) {
            if (vao) glDeleteVertexArrays(1, &vao);
            if (fbo) glDeleteFramebuffers(1, &fbo);
            if (texture) glDeleteTextures(1, &texture);
            if (program) {
                glUseProgram(0);
                glDeleteProgram(program);
            }
            if (fragment) glDeleteShader(fragment);
            if (vertex) glDeleteShader(vertex);
            if (glGetError && glGetError() != GL_NO_ERROR) ok = false;
            if (!eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT)) ok = false;
        }
        if (context && !eglDestroyContext(display, context)) ok = false;
        if (initialized && !eglTerminate(display)) ok = false;
        if (eglReleaseThread && !eglReleaseThread()) ok = false;
        if (client) dlclose(client);
        if (library) dlclose(library);
        return ok;
    }

    void run() {
        auto start = Clock::now();
        bool rendering = false;
        try {
            select_display();
            create_context();
            init_ms = elapsed(start);
            rendering = true;
            start = Clock::now();
            draw();
            next("cleanup");
        } catch (const Failure &failure) {
            status = failure.status;
            reason = failure.reason;
        }
        if (rendering) render_ms = elapsed(start);
        else init_ms = elapsed(start);
        if (!release()) {
            if (!reason.empty()) reason += "; ";
            reason += "GL or EGL cleanup error";
        } else if (stage == "cleanup") {
            next("");
            status = "qualified";
        }
    }

    void report() const {
        std::cout << R"({"schema_version":1,"api":)" << quote(api)
                  << R"(,"platform":)" << quote(platform)
                  << R"(,"device":)" << index << R"(,"observed_device":)" << observed
                  << R"(,"device_identity":)" << quote(identity)
                  << R"(,"devices":)" << strings(devices)
                  << R"(,"client_extensions":)" << quote(extensions)
                  << R"(,"requested_version":)" << quote(requested)
                  << R"(,"major":)" << major << R"(,"minor":)" << minor
                  << R"(,"version":)" << quote(version) << R"(,"glsl":)" << quote(glsl)
                  << R"(,"vendor":)" << quote(vendor) << R"(,"renderer":)" << quote(renderer)
                  << R"(,"passed":)" << strings(passed) << R"(,"framebuffer":)" << quote(framebuffer)
                  << R"(,"pixel":[)" << int(pixel[0]) << ',' << int(pixel[1]) << ','
                  << int(pixel[2]) << ',' << int(pixel[3]) << ']'
                  << R"(,"initialization_ms":)" << init_ms << R"(,"rendering_ms":)" << render_ms
                  << R"(,"status":)" << quote(status) << R"(,"failure_stage":)" << quote(stage)
                  << R"(,"reason":)" << quote(reason) << '}' << std::endl;
    }
};
} // namespace

//! @brief Emit one JSON record. Transport success is independent of qualification.
int main(int argc, char **argv) {
    if (argc != 4 && !(argc == 5 && string(argv[4]) == "--measure")) return 2;
    Probe probe;
    probe.api = argv[1];
    probe.platform = argv[2];
    string device = argv[3];
    if (probe.api != "opengl" && probe.api != "gles") return 2;
    probe.requested = probe.api == "gles" ? "3.0" : "3.3";
    if (probe.platform == "device") {
        if (device.empty() || device.size() > 3 || device.find_first_not_of("0123456789") != string::npos)
            return 2;
        probe.index = std::stoi(device);
    } else if (probe.platform != "surfaceless" || device != "-1") return 2;
    probe.run();
    probe.report();
    if (argc == 5) {
        pollfd ack{STDIN_FILENO, POLLIN, 0};
        poll(&ack, 1, 2000);
    }
    return 0;
}
