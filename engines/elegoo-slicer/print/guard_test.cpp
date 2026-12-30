// Synthetic types only. Neither partial link nor any slicer object is linked here.
#include "refuse.hpp"
#include <string_view>
#include <vector>

namespace Slic3r {
struct Model {
    bool enabled;
    bool is_need_backup() const { return enabled; }
};
struct ModelObject {
    Model *model;
    Model *get_model() const { return model; }
    std::vector<int> volumes{1}, instances{1};
};
#include "backup.inc"
}

static int test_save(std::string_view test, Slic3r::ModelObject &object)
{
    if (test == "detached")
        object.model = nullptr;
    else if (test == "disabled")
        object.model->enabled = false;
    else if (test == "no-volumes")
        object.volumes.clear();
    else if (test == "no-instances")
        object.instances.clear();
    else if (test != "save")
        return 2;
    Slic3r::save_object_mesh(object);
    return 0;
}

int main(int argc, char **argv)
{
    using namespace Slic3r;
    if (argc != 2)
        return 2;
    const std::string_view test = argv[1];
    Model model{true};
    ModelObject object{&model};
    if (test == "delete")
        delete_object_mesh(object);
    else if (test == "remove" || test == "remove-all")
        remove_backup(model, test == "remove-all");
    else
        return test_save(test, object);
}
