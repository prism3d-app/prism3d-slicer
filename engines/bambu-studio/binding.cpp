// Experimental native comparison port, not an application executor.
#include "conformance.hpp"

#include <fstream>
#include <iostream>
#include <sys/wait.h>
#include <unistd.h>

namespace {
using namespace prism3d::slic3r;

struct Part {
    Geometry geometry;
    unsigned material;
};

struct Plate {
    std::string mode;
    std::vector<Part> parts;
};

// Binary STL is only the release CLI's geometry transport. Tool assignments
// are passed independently, in the same order as the validated parts.
struct Binding {
    inline static int active = 0;
    std::string mode;
    std::vector<std::string> meshes;
    std::string archive;

    Binding() { ++active; }
    ~Binding() { --active; }

    static bool supports(const Plate &input)
    {
        if (input.mode == "pair")
            return input.parts.size() == 2;
        return input.parts.size() == 1 &&
            (input.mode == "single" || input.mode == "retarget" || input.mode == "sdk-single");
    }

    bool setup(const Plate &input)
    {
        mode = input.mode;
        return true;
    }

    bool begin_part(const Part &part)
    {
        if (part.material != meshes.size() || part.geometry.floats != 108)
            return false;
        auto &mesh = meshes.emplace_back(84, '\0');
        mesh.replace(0, 5, "Prism");
        mesh[80] = 12;
        return true;
    }

    bool triangle(Point a, Point b, Point c)
    {
        auto &mesh = meshes.back();
        mesh.append(12, '\0');
        for (const auto &point : {a, b, c}) {
            for (const double coordinate : point) {
                if (coordinate < 0 || coordinate > 320)
                    return false;
                const float value = static_cast<float>(coordinate);
                mesh.append(reinterpret_cast<const char *>(&value), sizeof(value));
            }
        }
        mesh.append(2, '\0');
        return true;
    }

    template<class Check>
    bool slice(Check check)
    {
        for (std::size_t i = 0; i < meshes.size(); ++i) {
            std::ofstream file("box" + std::to_string(i) + ".stl", std::ios::binary);
            file << meshes[i];
            file.close();
            if (!file || check())
                return false;
        }
        const auto pid = fork();
        if (pid == 0) {
            execl("/usr/bin/python3", "python3", "-B", "/release.py", mode.c_str(), nullptr);
            _exit(127);
        }
        int status = 0;
        if (pid < 0 || waitpid(pid, &status, 0) != pid || status != 0)
            return false;
        archive = "plate.3mf";
        return !check();
    }

    template<class Write>
    bool export_to(Write write)
    {
        std::ifstream file(archive, std::ios::binary);
        std::array<char, 4096> block;
        while (file) {
            file.read(block.data(), block.size());
            if (file.gcount() && !write(block.data(), file.gcount()))
                return false;
        }
        return file.eof() && !file.bad();
    }
};

// A real ZIP contains UUIDs and variable-length timestamps. Replay the
// inspected output for deterministic byte limits, never re-slice in a retry.
struct Replay : Binding {
    template<class Check>
    bool slice(Check check)
    {
        archive = "plate.3mf";
        return !check();
    }
};

Plate read_plate(std::array<std::array<float, 108>, 2> &storage)
{
    Plate input;
    unsigned count;
    if (!(std::cin >> input.mode >> count) || count > storage.size())
        throw std::runtime_error("Invalid test plate");
    for (unsigned i = 0; i < count; ++i) {
        Part part{{storage[i].data(), storage[i].size(), {}}, 0};
        std::cin >> part.material;
        for (auto &n : part.geometry.transform)
            std::cin >> n;
        for (auto &n : storage[i])
            std::cin >> n;
        if (!std::cin)
            throw std::runtime_error("Incomplete mesh");
        input.parts.push_back(part);
    }
    std::string extra;
    if (std::cin >> extra)
        throw std::runtime_error("Unexpected input");
    return input;
}

void exercise()
{
    std::array<std::array<float, 108>, 2> storage{};
    const auto input = read_plate(storage);
    testing::Host host;
    const auto result = run<Binding>(input, 512 * 1024, host);
    if (!std::holds_alternative<std::string>(result))
        throw std::runtime_error("No complete Bambu result");
    const auto &bytes = std::get<std::string>(result);
    testing::conformance<Replay>(input, Plate{"unsupported", input.parts}, bytes.size(),
        [] { return Binding::active == 0; }, [&](const auto &control) { return control == bytes; });
    std::ifstream report("report.json");
    std::string line;
    if (!std::getline(report, line) || line.size() > 4096)
        throw std::runtime_error("Missing inspection");
    std::cout << line << '\n' << bytes;
}
} // namespace

int main()
{
    try {
        exercise();
        return std::cout ? 0 : 1;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
