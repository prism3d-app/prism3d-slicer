#include "cad-box.hpp"
#include "Format/STEP.hpp"

#include <cstdio>
#include <fstream>
#include <string>

int main()
{
    using Status = Slic3r::Step::Step_Status;
    const std::string box = "/tmp/bambu-import-box.step";
    if (!write_step_box(box.c_str()))
        return 1;

    {
        Slic3r::Step step(box);
        if (step.load() != Status::LOAD_SUCCESS || !step.has_unit() ||
            step.get_triangle_num(0.01, 0.5) != 12)
            return 2;
    }
    if (std::remove(box.c_str()) != 0)
        return 3;

    const std::string invalid = "/tmp/bambu-import-invalid.step";
    if (!(std::ofstream(invalid) << "not a STEP file\n"))
        return 4;
    {
        Slic3r::Step step(invalid);
        if (step.load() != Status::LOAD_ERROR)
            return 5;
    }
    if (std::remove(invalid.c_str()) != 0)
        return 6;

    std::puts("Stock Bambu STEP reader meshed 12 triangles and refused malformed STEP");
}
