#pragma once

#include <algorithm>
#include <cstdio>
#include <memory>
#include <string>

namespace prism3d::orca {

constexpr std::size_t max_bytes = 160 * 1024 * 1024;

// The expected length comes from the processor, not from the file itself.
// The SDK owns the only output buffer and discards it on any late failure.
template<class Write>
bool read_final(const std::string &path, std::size_t expected, Write write)
{
    if (!expected || expected > max_bytes)
        return false;
    std::unique_ptr<std::FILE, decltype(&std::fclose)> file(std::fopen(path.c_str(), "rb"), std::fclose);
    if (!file)
        return false;
    char block[64 * 1024];
    while (expected) {
        const auto count = std::min(expected, sizeof(block));
        if (std::fread(block, 1, count, file.get()) != count || !write(block, count))
            return false;
        expected -= count;
    }
    return std::fgetc(file.get()) == EOF && std::feof(file.get()) && !std::ferror(file.get()) &&
           std::fclose(file.release()) == 0;
}

} // namespace prism3d::orca
