// Native Layer::make_perimeters saves both masks on the single region.
// Read them after Print::process without regenerating either from the walls.
json fill_ring(const ExPolygons &polygons, const Point &shift)
{
    if (polygons.size() != 1 || !polygons.front().holes.empty())
        throw std::runtime_error("expected one solid fill boundary");
    json points = json::array();
    for (const Point &p : polygons.front().contour.points)
        points.push_back({p.x() + shift.x(), p.y() + shift.y()});
    return points;
}

void observe_fill(const PrintObject &object, const std::string &name)
{
    const Point shift = object.instances().front().shift_without_plate_offset();
    json layers = json::array();
    for (const Layer *layer : object.layers()) {
        const auto *region = layer->get_region(0);
        layers.push_back({{"fill", fill_ring(region->fill_expolygons, shift)},
                          {"noOverlap", fill_ring(region->fill_no_overlap_expolygons, shift)}});
    }
    std::ofstream(name + ".fill.json") << layers;
}
