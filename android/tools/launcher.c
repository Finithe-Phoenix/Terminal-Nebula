// CPython CLI for Android. Modules are loaded only from PackageManager's ABI
// directory. The standard library stays inside the signed APK, including for -I.
#include <Python.h>
#include <dlfcn.h>
#include <limits.h>
#include <unistd.h>

static char libraries[PATH_MAX];

static void *library(const char *file) {
    char path[PATH_MAX];
    if (snprintf(path, sizeof(path), "%s/%s", libraries, file) >= sizeof(path))
        return NULL;
    return dlopen(path, RTLD_NOW | RTLD_LOCAL);
}

static PyObject *extension(const char *name, const char *file, const char *symbol) {
    static void *sqlite;
    if (!strcmp(name, "_sqlite3") && !sqlite)
        sqlite = library("libsqlite3_python.so");
    void *handle = library(file);
    PyObject *(*init)(void) = handle ? dlsym(handle, symbol) : NULL;
    if (!init) {
        PyErr_Format(PyExc_ImportError, "Cannot load %s: %s", name, dlerror());
        return NULL;
    }
    return init();
}

#define MODULE(name) static PyObject *load_##name(void) { \
    return extension(#name, "libnebpy_" #name ".so", "PyInit_" #name); }
#include "modules.h"
#undef MODULE

static void check(PyStatus status) {
    if (PyStatus_Exception(status))
        Py_ExitStatusException(status);
}

int main(int argc, char **argv) {
    char exe[PATH_MAX], apk[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (n <= 0 || n >= sizeof(exe) - 1) return 126;
    exe[n] = 0;
    strcpy(libraries, exe);
    char *end = strrchr(libraries, '/');
    if (!end) return 126;
    *end = 0;
    // Android installs a standalone APK as base.apk beside lib/<abi>.
    if (snprintf(apk, sizeof(apk), "%s/../../base.apk/assets/py314", libraries) >= sizeof(apk))
        return 126;
#define MODULE(name) if (PyImport_AppendInittab(#name, load_##name) < 0) return 126;
#include "modules.h"
#undef MODULE
    PyConfig config;
    PyConfig_InitPythonConfig(&config);
    config.write_bytecode = 0;
    config.pathconfig_warnings = 0;
    config.module_search_paths_set = 1;
    check(PyConfig_SetBytesArgv(&config, argc, argv));
    check(PyConfig_SetBytesString(&config, &config.executable, exe));
    wchar_t *path = Py_DecodeLocale(apk, NULL);
    if (!path) return 126;
    check(PyWideStringList_Append(&config.module_search_paths, path));
    PyMem_RawFree(path);
    check(Py_InitializeFromConfig(&config));
    PyConfig_Clear(&config);
    return Py_RunMain();
}
