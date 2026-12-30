// Included by the observation build of pipeline/slice.cpp only, after
// Print::process and before any G-code seam choice, clipping or rounding.
json observe_loop(const ExtrusionEntity &entity, const Point &shift)
{
    const auto *loop = dynamic_cast<const ExtrusionLoop *>(&entity);
    if (!loop || loop->paths.size() != 1)
        throw std::runtime_error("expected a single-path perimeter loop");
    const auto &path = loop->paths.front();
    if (path.is_force_no_extrusion() ||
        (path.role() != erPerimeter && path.role() != erExternalPerimeter))
        throw std::runtime_error("unexpected perimeter role");
    json points = json::array();
    for (const Point &p : path.polyline.points)
        points.push_back({p.x() + shift.x(), p.y() + shift.y()});
    return {{"role", int(path.role())}, {"width", path.width}, {"height", path.height},
            {"mm3PerMm", path.mm3_per_mm}, {"points", points}};
}

void observe(const PrintObject &object, const std::string &name)
{
    if (object.instances().size() != 1 || object.config().wall_generator.value != PerimeterGeneratorType::Classic)
        throw std::runtime_error("expected one classic instance");
    const Point shift = object.instances().front().shift_without_plate_offset();
    json layers = json::array();
    for (const Layer *layer : object.layers()) {
        if (layer->region_count() != 1)
            throw std::runtime_error("expected one perimeter region");
        auto perimeters = layer->get_region(0)->perimeters.flatten();
        json loops = json::array();
        for (const auto *entity : perimeters.entities)
            loops.push_back(observe_loop(*entity, shift));
        layers.push_back(loops);
    }
    std::ofstream(name + ".walls.json") << layers;
}
