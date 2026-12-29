// Single invocation in one disposable serial worker. The diagnostic keeps
// Orca's file path intact as an independent check on the captured stream.
#include "bounded_output.hpp"

#include <emscripten.h>
#include <emscripten/heap.h>
#include <cerrno>
#include <cstdlib>
#include <cstring>
#include <functional>

extern "C" size_t slice(size_t triangles);
extern "C" const char *gcode();

namespace {
using namespace prism3d::slic3r;
std::function<bool(const char *, size_t)> capture;
size_t accepted = 0;
size_t attempted = 0;
size_t reserved = 0;

OutputError pressure_test()
{
    // Make the heap grow while exporting. Each request fits alone, but the
    // two together plus the running engine cannot fit the 512 MiB maximum.
    // Keep both results observable to the optimizer; do not exhaust host RAM.
    const auto count = emscripten_get_heap_size();
    void *volatile first = std::malloc(count);
    if (!first)
        return OutputError::export_failed;
    reserved = count;
    void *volatile second = std::malloc(count);
    const bool refused = !second;
    std::free(second);
    std::free(first);
    return refused ? OutputError::allocation_failed : OutputError::export_failed;
}

std::optional<OutputError> check(bool revoke, bool pressure)
{
    if (accepted && revoke)
        return OutputError::access_denied;
    if (accepted && pressure)
        return pressure_test();
    return std::nullopt;
}
}

// Called by the real GCodeFileWriter before each fwrite, including flush.
bool accept_output_block(const char *data, size_t count)
{
    attempted = count;
    if (!capture || !capture(data, count))
        return false;
    accepted += count;
    return true;
}

extern "C" {
EMSCRIPTEN_KEEPALIVE int no_space() { return ENOSPC; }
EMSCRIPTEN_KEEPALIVE size_t accepted_bytes() { return accepted; }
EMSCRIPTEN_KEEPALIVE size_t block_bytes() { return attempted; }
EMSCRIPTEN_KEEPALIVE size_t pressure_bytes() { return reserved; }

EMSCRIPTEN_KEEPALIVE const char *probe(size_t triangles, size_t limit, bool revoke, bool pressure)
{
    size_t length = 0;
    auto result = export_bounded(limit, [=] { return check(revoke, pressure); }, [&](auto write) {
        capture = write;
        length = slice(triangles);
        capture = {};
        return length != 0;
    });
    if (auto error = std::get_if<OutputError>(&result)) {
        switch (*error) {
        case OutputError::limit_exceeded: return "output-limit";
        case OutputError::access_denied: return "access-denied";
        case OutputError::allocation_failed: return "allocation-failed";
        default: return "failed";
        }
    }
    const auto &bytes = std::get<std::string>(result);
    if (bytes.size() != length || std::memcmp(bytes.data(), gcode(), length) != 0)
        return "stream-mismatch";
    return "returned";
}
}
