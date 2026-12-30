#pragma once

// One process or module per fixture. No general override or profile API.
enum class Ledge : unsigned { Unsupported, Tree, Supported, Dual };
inline Ledge ledge;
