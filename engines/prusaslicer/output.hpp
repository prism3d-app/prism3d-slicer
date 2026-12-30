#pragma once

#include <cstdio>
#include <functional>
#include <stdexcept>

namespace prism3d::prusa {

// Prusa writes its final bytes sequentially to a FILE*, then reopens
// BGCODE for preview indexing. Tee only accepted bytes to private scratch.
class Output {
    using Writer = std::function<bool(const char *, size_t)>;
    Writer write;
    FILE *scratch = nullptr;
    bool failed = false;
    bool closed = false;
    inline static thread_local Output *current = nullptr;

    static ssize_t append(void *cookie, const char *data, size_t length) noexcept
    {
        auto &self = *static_cast<Output *>(cookie);
        try {
            if (!self.failed && self.write(data, length) &&
                std::fwrite(data, 1, length, self.scratch) == length)
                return static_cast<ssize_t>(length);
        } catch (...) {
            // Don't unwind through libc. The sticky failure discards the job.
        }
        self.failed = true;
        return 0;
    }

    // LibBGCode records block positions with ftell. No backpatches.
    static int position(void *cookie, off64_t *offset, int whence) noexcept
    {
        auto &self = *static_cast<Output *>(cookie);
        if (*offset == 0 && whence == SEEK_CUR && (*offset = std::ftell(self.scratch)) >= 0)
            return 0;
        self.failed = true;
        return -1;
    }

    static int finish(void *cookie) noexcept
    {
        auto &self = *static_cast<Output *>(cookie);
        const int result = std::fclose(self.scratch);
        self.scratch = nullptr;
        self.closed = result == 0;
        return result;
    }

public:
    explicit Output(Writer writer) : write(std::move(writer))
    {
        if (current)
            throw std::logic_error("nested Prusa export");
        current = this;
    }
    Output(const Output &) = delete;
    ~Output()
    {
        current = nullptr;
        if (scratch)
            std::fclose(scratch);
    }
    bool complete() const { return closed && !failed; }

    static FILE *open(const char *path)
    {
        if (!current || current->scratch || current->closed)
            return nullptr;
        current->scratch = std::fopen(path, "wbx");
        if (!current->scratch)
            return nullptr;
        return fopencookie(current, "wb", {nullptr, append, position, finish});
    }
};

} // namespace prism3d::prusa

namespace Slic3r {
FILE *prism3d_output(const char *path) { return prism3d::prusa::Output::open(path); }
}
