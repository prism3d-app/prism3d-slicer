// Observe the typed input and actual simplified infill entities from Print.
// Only the local surface and instance translation go to the pattern worker.
json scan_path(const ExtrusionEntity &entity, ExtrusionRole role, Point shift)
{
    const auto *path = dynamic_cast<const ExtrusionPath *>(&entity);
    if (!path || path->role() != role || path->is_force_no_extrusion())
        throw std::runtime_error("unexpected solid infill entity");
    json points = json::array();
    for (const auto &p : path->polyline.points)
        points.push_back({p.x() + shift.x(), p.y() + shift.y()});
    return {{"role", int(path->role())}, {"width", path->width}, {"height", path->height},
            {"mm3PerMm", path->mm3_per_mm}, {"points", points}};
}

json scan_vertices(const LayerRegion &region, SurfaceType expected)
{
    const auto &surfaces = region.fill_surfaces.surfaces;
    if (surfaces.size() != 1 || surfaces.front().surface_type != expected)
        throw std::runtime_error("expected one solid exterior surface");
    const auto &surface = surfaces.front();
    if (!surface.expolygon.holes.empty() || surface.thickness_layers != 1 || surface.bridge_angle >= 0)
        throw std::runtime_error("unexpected solid infill geometry");
    json vertices = json::array();
    for (const auto &p : surface.expolygon.contour.points)
        vertices.push_back({p.x(), p.y()});
    return vertices;
}

json scan_layer(const Layer &layer, Point shift)
{
    const auto &region = *layer.get_region(0);
    const bool top = layer.id() == 14;
    const auto vertices = scan_vertices(region, top ? stTop : stBottom);
    json paths = json::array();
    auto fills = region.fills.flatten();
    size_t gaps = 0;
    for (const auto *entity : fills.entities) {
        if (entity->role() == erGapFill)
            ++gaps;
        else
            paths.push_back(scan_path(*entity, top ? erTopSolidInfill : erBottomSurface, shift));
    }
    if (paths.empty())
        throw std::runtime_error("no native solid infill");
    return {{"layer", layer.id()}, {"vertices", vertices}, {"paths", paths}, {"gapEntities", gaps}};
}

void observe_scan(const PrintObject &object, const std::string &name)
{
    const Point shift = object.instances().front().shift_without_plate_offset();
    if (object.layers().size() != 15)
        throw std::runtime_error("unexpected scan layer count");
    std::ofstream(name + ".scan.json") << json{
        {"shift", {shift.x(), shift.y()}},
        {"surfaces", {scan_layer(*object.layers().front(), shift), scan_layer(*object.layers().back(), shift)}}};
}
