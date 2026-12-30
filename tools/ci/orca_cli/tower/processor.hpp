#pragma once

#include <nlohmann/json.hpp>

namespace tower {
// Single-use worker, like the ledge fixture. A missing capture stays null.
inline nlohmann::json processor;

template<class Result>
nlohmann::json warnings(const Result &result)
{
    auto rows = nlohmann::json::array();
    for (const auto &w : result.warnings)
        rows.push_back({{"code", w.error_code}, {"level", w.level},
                        {"message", w.msg}, {"params", w.params}});
    return rows;
}
}
