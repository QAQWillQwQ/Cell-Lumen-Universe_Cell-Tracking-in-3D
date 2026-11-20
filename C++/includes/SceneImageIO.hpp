#pragma once
#include "SceneEvidence.hpp"
#include <cstddef>
#include <filesystem>

namespace celluniverse::scene {
// Read every grayscale IFD as one Z slice, preserving stored sample values.
// Dimensions and supported layout are validated before allocating the volume.
// limitBytes covers double output, one decode buffer, directory bookkeeping and
// a separately enforced cumulative libtiff allocation allowance.
Volume loadTiff(const std::filesystem::path& path, std::size_t limitBytes);
}
