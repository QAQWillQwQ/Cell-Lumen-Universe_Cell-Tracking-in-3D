#pragma once
#include "SceneEvidence.hpp"
#include <cstddef>
#include <filesystem>
#include <string>

namespace celluniverse::scene {
// Read every grayscale IFD as one Z slice, preserving stored sample values.
// Dimensions and supported layout are validated before allocating the volume.
// limitBytes covers double output, one decode buffer, directory bookkeeping and
// a separately enforced cumulative libtiff allocation allowance.
Volume loadTiff(const std::filesystem::path& path, std::size_t limitBytes);
struct TiffWithDigest {
    Volume image;
    std::string dtype;
    std::string arraySha256;
};
// Hash matches Python shape + native sample dtype + C-order decoded bytes.
// Original TIFF file SHA is a separate binding. Nonfinite samples fail explicitly.
TiffWithDigest loadTiffWithDigest(const std::filesystem::path& path, std::size_t limitBytes);
}
