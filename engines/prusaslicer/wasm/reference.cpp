#include "layers.hpp"
#include <convert/convert.hpp>
#include <libslic3r/Fill/FillRectilinear.hpp>
#include <libslic3r/GCode/GCodeProcessor.hpp>
#include <libslic3r/Layer.hpp>
#include <libslic3r/Print.hpp>
#include <libslic3r/Surface.hpp>
#include <tbb/global_control.h>

#include <fstream>

#ifdef PRUSA_SURFACE_TRACE
#include "surface-trace.hpp"
#endif

namespace {
using namespace Slic3r;

// Direct layer loop on native, without the browser scheduler or writer.
void infill(const std::string &name, const prism3d::prusa::Layers &layers)
{
    std::ofstream out(name + ".paths", std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    const auto word = [&](int32_t n) { out.write(reinterpret_cast<const char *>(&n), sizeof(n)); };
    FillParams params;
    params.density = 0.5f;
    FillRectilinear fill;
    fill.angle = 0;
    fill.spacing = 0.3;
    for (size_t i = 0; i < layers.size(); ++i) {
        fill.layer_id = i;
        fill.z = (i + 1) / 5.0;
        Polylines paths;
        for (const auto &region : layers[i]) {
            const Surface surface(stInternal, region);
            auto lines = fill.fill_surface(&surface, params);
            if (lines.empty())
                throw std::runtime_error("empty native infill");
            append(paths, std::move(lines));
        }
        word(paths.size());
        for (const auto &path : paths) {
            word(path.points.size());
            for (const auto &point : path.points) {
                word(point.x());
                word(point.y());
            }
        }
    }
    out.close();
}

void write_word(std::ofstream &out, int32_t n)
{
    out.write(reinterpret_cast<const char *>(&n), sizeof(n));
}

void write_collection(std::ofstream &out, const ExtrusionEntityCollection &collection, const Point &shift)
{
    write_word(out, std::lround(collection.total_volume() * 1000));
    auto paths = collection.as_polylines();
    write_word(out, paths.size());
    for (const auto &path : paths) {
        write_word(out, path.points.size());
        for (const auto &p : path.points) {
            write_word(out, p.x() + shift.x());
            write_word(out, p.y() + shift.y());
        }
    }
}

// Unlike the browser, apply the placement via the native model instance.
void plan(const std::string &name, const indexed_triangle_set &mesh)
{
    Model model;
    auto *instance = model.add_object(name.c_str(), "", TriangleMesh(mesh))->add_instance();
    instance->set_offset(Vec3d(33, 27, 0));
    auto config = DynamicPrintConfig::full_print_config();
    config.option<ConfigOptionFloat>("layer_height")->value = 0.2;
    config.option<ConfigOptionFloatOrPercent>("first_layer_height")->value = 0.2;
    config.option<ConfigOptionFloatOrPercent>("first_layer_height")->percent = false;
    config.normalize_fdm();
    Print print;
    print.set_status_callback([](const auto &) {});
    print.apply(model, config);
    if (print.empty() || !print.validate().empty())
        throw std::runtime_error("invalid native plan");
#ifdef PRUSA_SURFACE_TRACE
    prism3d::prusa::surface_trace::reset();
#endif
    print.process();
    const auto &object = *print.objects().front();
    const auto &shift = object.instances().at(0).shift;
    std::ofstream out(name + ".plan", std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
#ifdef PRUSA_SURFACE_TRACE
    namespace trace = prism3d::prusa::surface_trace;
    for (size_t i = 0; i < trace::layers.size(); ++i)
        if (const char *reason = trace::records[i].failure())
            throw std::runtime_error(name + " layer " + std::to_string(trace::layers[i]) + ": " + reason);
    if (!prism3d::prusa::surface_trace::emit([&](const char *p, size_t n) {
            out.write(p, n);
            return true;
        }, shift))
        throw std::runtime_error(name + ": native surface trace write failed");
#endif
    for (const auto *layer : object.layers()) {
        write_word(out, std::lround(layer->print_z * 1000));
        const auto &region = *layer->regions().at(0);
        write_collection(out, region.perimeters(), shift);
        write_collection(out, region.fills(), shift);
    }
    out.close();
}

void reference(const std::string &name, const indexed_triangle_set &mesh)
{
    std::ofstream vertices(name + ".xyz", std::ios::binary);
    vertices.exceptions(std::ios::badbit | std::ios::failbit);
    for (const auto &face : mesh.indices)
        for (int i = 0; i < 3; ++i)
            vertices.write(reinterpret_cast<const char *>(mesh.vertices[face[i]].data()), 3 * sizeof(float));
    vertices.close();

    // Direct native API with indexed vertices and upstream placement.
    // The WASM path instead receives triangle soup and uses adapter::place.
    MeshSlicingParamsEx params;
    params.trafo.translate(Vec3d(33, 27, 0));
    params.closing_radius = 0.049f;
    std::vector<float> planes;
    for (int i = 1; i < 30; i += 2)
        planes.push_back(float(i) / 10);
    auto layers = slice_mesh_ex(mesh, planes, params);
    std::ofstream out(name + ".layers", std::ios::binary);
    out.exceptions(std::ios::badbit | std::ios::failbit);
    prism3d::prusa::export_layers(layers, [&](const char *p, size_t n) {
        out.write(p, n);
        return true;
    });
    out.close();
    infill(name, layers);
    plan(name, mesh);
}

void convert(const std::string &source, const std::string &target, bool encode)
{
    using File = std::unique_ptr<FILE, decltype(&std::fclose)>;
    File input(std::fopen(source.c_str(), "rb"), std::fclose);
    File output(std::fopen(target.c_str(), "wbx"), std::fclose);
    if (!input || !output)
        throw std::runtime_error("native conversion files");
    auto status = encode
        ? bgcode::convert::from_ascii_to_binary(*input, *output, GCodeProcessor::get_binarizer_config())
        : bgcode::convert::from_binary_to_ascii(*input, *output, true);
    if (std::fclose(output.release()) || status != bgcode::core::EResult::Success)
        throw std::runtime_error("native conversion failed");
}
} // namespace

int main()
{
    tbb::global_control serial(tbb::global_control::max_allowed_parallelism, 1);
    thread_count = 1;
    auto box = its_make_cube(10, 8, 3);
    reference("box", box);
    reference("roof", its_make_prism(10, 8, 3));
    auto cavity = its_make_cube(4, 4, 2);
    for (auto &p : cavity.vertices)
        p += Vec3f(3, 2, 0.5f);
    its_flip_triangles(cavity);
    its_merge(box, std::move(cavity));
    reference("hollow", box);
    auto second = its_make_cube(10, 8, 3);
    for (auto &p : second.vertices)
        p.x() += 14;
    its_merge(box, std::move(second));
    reference("islands", box);

    for (std::string model : {"COREONEL", "MK4S", "MINIIS"}) {
        convert(model + ".bgcode", model + ".decoded", false);
        convert(model + ".gcode", model + ".encoded", true);
        convert(model + ".encoded", model + ".roundtrip", false);
    }
}
