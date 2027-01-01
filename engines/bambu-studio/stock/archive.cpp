#include "miniz_extension.hpp"

#include <array>
#include <cstdio>
#include <string_view>

namespace {
constexpr char path[] = "/tmp/bambu-archive-probe.zip";
constexpr char member[] = "fixture.txt";
constexpr std::string_view payload = "Bambu Studio ZIP I/O probe\n";

bool write_fixture()
{
    mz_zip_archive archive{};
    if (!Slic3r::open_zip_writer(&archive, path))
        return false;
    const bool written = mz_zip_writer_add_mem(&archive, member, payload.data(), payload.size(), MZ_DEFAULT_COMPRESSION)
        && mz_zip_writer_finalize_archive(&archive);
    return Slic3r::close_zip_writer(&archive) && written;
}

bool read_fixture()
{
    mz_zip_archive archive{};
    if (!Slic3r::open_zip_reader(&archive, path))
        return false;
    std::array<char, payload.size()> bytes{};
    const bool correct = mz_zip_reader_get_num_files(&archive) == 1
        && mz_zip_reader_extract_file_to_mem(&archive, member, bytes.data(), bytes.size(), 0)
        && std::string_view(bytes.data(), bytes.size()) == payload;
    return Slic3r::close_zip_reader(&archive) && correct;
}
} // namespace

int main()
{
    if (!write_fixture() || !read_fixture() || std::remove(path) != 0)
        return 1;
    mz_zip_archive missing{};
    if (Slic3r::open_zip_reader(&missing, path)) {
        Slic3r::close_zip_reader(&missing);
        return 2;
    }
    std::puts("Stock Bambu Studio miniz wrapper round-tripped one private ZIP member and refused the removed file");
}
