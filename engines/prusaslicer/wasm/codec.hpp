#pragma once

#include "families/slic3r/bounded_output.hpp"
#include <convert/convert.hpp>
#include <libslic3r/GCode/GCodeProcessor.hpp>

namespace prism3d::prusa {

// Emscripten musl: sequential writes plus ftell only. No MEMFS, path
// access, scratch mirror or complete output buffered before the cap.
template<class Write>
struct Sink {
    Write write;
    off_t accepted = 0;

    static ssize_t append(void *ptr, const char *data, size_t size) noexcept
    {
        auto &sink = *static_cast<Sink *>(ptr);
        if (!sink.write(data, size))
            return -1;
        sink.accepted += size;
        return size;
    }
    static int tell(void *ptr, off_t *offset, int whence) noexcept
    {
        if (whence != SEEK_CUR || *offset != 0)
            return -1;
        *offset = static_cast<Sink *>(ptr)->accepted;
        return 0;
    }
};

inline bool transcode(FILE &input, FILE &output, bool encode)
{
    using namespace bgcode;
    if (encode)
        return convert::from_ascii_to_binary(input, output, Slic3r::GCodeProcessor::get_binarizer_config())
            == core::EResult::Success;
    core::FileHeader header;
    if (core::read_header(input, header, nullptr) != core::EResult::Success ||
        header.version != 1 || header.checksum_type != uint16_t(core::EChecksumType::CRC32))
        return false;
    std::rewind(&input);
    return convert::from_binary_to_ascii(input, output, true) == core::EResult::Success;
}

inline slic3r::OutputResult convert(char *data, size_t size, bool encode, size_t limit)
{
    using File = std::unique_ptr<FILE, decltype(&std::fclose)>;
    bgcode::binarize::set_max_block_data_size(128 * 1024);
    return slic3r::export_bounded(limit, [] { return std::optional<slic3r::OutputError>{}; }, [&](auto write) {
        Sink<decltype(write)> sink{write};
        File input(fmemopen(data, size, "rb"), std::fclose);
        File output(fopencookie(&sink, "wb", {nullptr, sink.append, sink.tell, nullptr}), std::fclose);
        if (!input || !output || std::setvbuf(output.get(), nullptr, _IONBF, 0))
            return false;
        return transcode(*input, *output, encode) && !std::ferror(input.get()) && !std::ferror(output.get()) &&
               std::fclose(output.release()) == 0;
    });
}

} // namespace prism3d::prusa
