#include "cad-box.hpp"
#include "Format/STEP.hpp"

#include <cstdio>
#include <fstream>
#include <string>

namespace {
using Status = Slic3r::Step::Step_Status;

bool meshes_box()
{
    const std::string path = "/tmp/bambu-import-box.step";
    if (!write_step_box(path.c_str()))
        return false;

    bool matched;
    {
        Slic3r::Step step(path);
        matched = step.load() == Status::LOAD_SUCCESS && step.has_unit() &&
            step.get_triangle_num(0.01, 0.5) == 12;
    }
    return std::remove(path.c_str()) == 0 && matched;
}

bool refuses_invalid_step()
{
    const std::string path = "/tmp/bambu-import-invalid.step";
    if (!(std::ofstream(path) << "not a STEP file\n"))
        return false;

    bool refused;
    {
        Slic3r::Step step(path);
        refused = step.load() == Status::LOAD_ERROR;
    }
    return std::remove(path.c_str()) == 0 && refused;
}
}

int main()
{
    if (!meshes_box()) {
        std::fputs("Bambu STEP box replay failed\n", stderr);
        return 1;
    }
    if (!refuses_invalid_step()) {
        std::fputs("Bambu malformed STEP replay failed\n", stderr);
        return 2;
    }
    std::puts("Stock Bambu STEP reader meshed 12 triangles and refused malformed STEP");
}
