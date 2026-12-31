#include "bounded_output.hpp"
#include "final_output.hpp"

#include <cassert>
#include <fstream>

using namespace prism3d::slic3r;
using namespace prism3d::orca;

int main(int argc, char **argv)
{
    assert(argc == 2); // A fresh path inside a disposable test directory.
    const std::string path = argv[1];
    std::string data(128 * 1024, 'x');
    data[0] = '\0';
    data += "end\n";
    const auto size = data.size();
    const auto attempt = [&](std::size_t expected, std::size_t limit) {
        return export_bounded(limit, [] { return std::optional<OutputError>{}; },
            [&](auto write) { return read_final(path, expected, write); });
    };
    assert(std::get<OutputError>(attempt(size, size)) == OutputError::export_failed);
    {
        std::ofstream file(path, std::ios::binary);
        file << data;
        file.close();
        assert(file);
    }
    // A missing suffix or an unexpected extra byte invalidates even an
    // already streamed prefix. The writer keeps its own refusal on short caps.
    for (auto expected : {std::size_t{0}, size - 1, size + 1, max_bytes + 1})
        assert(std::get<OutputError>(attempt(expected, size)) == OutputError::export_failed);
    for (auto limit : {std::size_t{0}, size / 2, size - 1})
        assert(std::get<OutputError>(attempt(size, limit)) == OutputError::limit_exceeded);

    int calls = 0;
    assert(!read_final(path, size, [&](const char *, std::size_t count) {
        assert(count <= 64 * 1024);
        return ++calls < 2;
    }));
    assert(calls == 2);
    assert(std::get<std::string>(attempt(size, size)) == data);
}
