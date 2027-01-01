// Probe the stock Prusa binary output configuration with the pinned upstream
// codec's own redistributable fixture. This is not a slice or a library API.
#include "libslic3r/GCode/GCodeProcessor.hpp"
#include <convert/convert.hpp>

#include <algorithm>
#include <array>
#include <cctype>
#include <cstdio>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace {

using File = std::unique_ptr<FILE, decltype(&std::fclose)>;
using Result = bgcode::core::EResult;
constexpr std::size_t limit = 128 * 1024;
using Buffer = std::array<char, limit + 1>;

std::vector<std::string> movements(FILE *file)
{
    std::vector<std::string> moves;
    std::array<char, 1024> line{};
    while (std::fgets(line.data(), line.size(), file)) {
        std::string text(line.data());
        auto end = text.find(';');
        if (end != std::string::npos)
            text.resize(end);
        if (text.rfind("G0 ", 0) != 0 && text.rfind("G1 ", 0) != 0 &&
            text.rfind("G2 ", 0) != 0 && text.rfind("G3 ", 0) != 0)
            continue;
        text.erase(std::remove_if(text.begin(), text.end(), [](unsigned char c) { return std::isspace(c); }), text.end());
        moves.push_back(std::move(text));
    }
    if (std::ferror(file))
        moves.clear();
    return moves;
}

long size_of(FILE *file)
{
    if (std::fflush(file) || std::ferror(file))
        return -1;
    return std::ftell(file);
}

long encode(FILE &source, Buffer &binary)
{
    File output(fmemopen(binary.data(), binary.size(), "wb"), std::fclose);
    if (!output || std::setvbuf(output.get(), nullptr, _IONBF, 0))
        return -1;
    if (bgcode::convert::from_ascii_to_binary(source, *output,
            Slic3r::GCodeProcessor::get_binarizer_config()) != Result::Success)
        return -1;
    const auto bytes = size_of(output.get());
    return bytes > 4 && bytes <= long(limit) && std::string_view(binary.data(), 4) == "GCDE" ? bytes : -1;
}

Result decode(Buffer &binary, std::size_t length, Buffer &ascii, std::size_t capacity, long &bytes)
{
    File input(fmemopen(binary.data(), length, "rb"), std::fclose);
    File output(fmemopen(ascii.data(), capacity, "wb"), std::fclose);
    if (!input || !output || std::setvbuf(output.get(), nullptr, _IONBF, 0))
        return Result::WriteError;
    const auto result = bgcode::convert::from_binary_to_ascii(*input, *output, true);
    bytes = size_of(output.get());
    if (result == Result::Success && (bytes <= 0 || bytes > long(limit)))
        return Result::WriteError;
    return result;
}

bool round_trip_matches(Buffer &binary, std::size_t length, Buffer &ascii,
                        const std::vector<std::string> &expected)
{
    long decoded_bytes = 0;
    if (decode(binary, length, ascii, ascii.size(), decoded_bytes) != Result::Success)
        return false;
    File decoded(fmemopen(ascii.data(), decoded_bytes, "rb"), std::fclose);
    return decoded && movements(decoded.get()) == expected;
}

} // namespace

int main()
{
    File source(std::fopen("/fixture.gcode", "rb"), std::fclose);
    auto binary = std::make_unique<Buffer>();
    auto ascii = std::make_unique<Buffer>();
    if (!source)
        return 1;
    const auto expected = movements(source.get());
    if (expected.empty())
        return 2;
    std::rewind(source.get());
    const auto bytes = encode(*source, *binary);
    if (bytes < 0)
        return 3;
    if (!round_trip_matches(*binary, bytes, *ascii, expected))
        return 4;
    long decoded_bytes = 0;
    if (decode(*binary, bytes, *ascii, 32, decoded_bytes) != Result::WriteError)
        return 5;
    (*binary)[bytes - 1] ^= 1;
    if (decode(*binary, bytes, *ascii, ascii->size(), decoded_bytes) != Result::InvalidChecksum)
        return 6;
    std::puts("PrusaSlicer BGCODE round-trip passed bounded write and CRC controls");
    return 0;
}
