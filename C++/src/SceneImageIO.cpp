#include "SceneImageIO.hpp"

#include <tiffio.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <CommonCrypto/CommonDigest.h>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <memory>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace celluniverse::scene {
namespace {
constexpr std::size_t MiB = 1024ULL * 1024;
std::size_t checkedAdd(std::size_t a, std::size_t b) {
    if (b > std::numeric_limits<std::size_t>::max() - a)
        throw std::length_error("TIFF memory estimate overflows");
    return a + b;
}
std::size_t checkedMultiply(std::size_t a, std::size_t b) {
    if (b && a > std::numeric_limits<std::size_t>::max() / b)
        throw std::length_error("TIFF dimensions exceed supported integer range");
    return a * b;
}
void require(bool ok, const char* reason) {
    if (!ok) throw std::invalid_argument(reason);
}
struct ErrorState { std::string message, warning; };
int captureError(TIFF*, void* user, const char* module, const char* format, va_list args) {
    char buffer[2048];
    std::vsnprintf(buffer, sizeof buffer, format, args);
    auto* error = static_cast<ErrorState*>(user);
    error->message = std::string(module ? module : "libtiff") + ": " + buffer;
    return 1;
}
int captureWarning(TIFF*, void* user, const char* module, const char* format, va_list args) {
    char buffer[2048];
    std::vsnprintf(buffer, sizeof buffer, format, args);
    static_cast<ErrorState*>(user)->warning = std::string(module ? module : "libtiff") + ": " + buffer;
    return 1;
}
void checkWarnings(const ErrorState& error) {
    // Decoder warnings can describe repaired metadata or incomplete compressed
    // input. A native migration must not silently accept such a partial read.
    if (!error.warning.empty()) throw std::invalid_argument("TIFF warning requires explicit review: " + error.warning);
}
using Tiff = std::unique_ptr<TIFF, decltype(&TIFFClose)>;
Tiff open(const std::filesystem::path& path, std::size_t internalLimit, ErrorState& error) {
    if (!internalLimit || internalLimit > static_cast<std::size_t>(std::numeric_limits<tmsize_t>::max()))
        throw std::length_error("Invalid libtiff memory allowance");
    std::unique_ptr<TIFFOpenOptions, decltype(&TIFFOpenOptionsFree)> options(
        TIFFOpenOptionsAlloc(), TIFFOpenOptionsFree);
    if (!options) throw std::bad_alloc();
    TIFFOpenOptionsSetMaxSingleMemAlloc(options.get(), static_cast<tmsize_t>(internalLimit));
    TIFFOpenOptionsSetMaxCumulatedMemAlloc(options.get(), static_cast<tmsize_t>(internalLimit));
    TIFFOpenOptionsSetErrorHandlerExtR(options.get(), captureError, &error);
    TIFFOpenOptionsSetWarningHandlerExtR(options.get(), captureWarning, &error);
    error.message.clear();
    error.warning.clear();
    // 'm' disables mmap: the explicit cumulative allocation budget must also
    // bound raw compressed strip buffers, rather than mapping the whole file.
    Tiff result(TIFFOpenExt(path.string().c_str(), "rm", options.get()), TIFFClose);
    if (!result) throw std::runtime_error("Could not open TIFF: " + error.message);
    checkWarnings(error);
    return result;
}
struct Page {
    std::uint32_t width = 0, height = 0, tileWidth = 0, tileHeight = 0;
    std::uint16_t bits = 0, sampleFormat = 0, compression = 0;
    bool tiled = false;
    std::size_t scratchBytes = 0, encodedBytes = 0, striles = 0;
    std::uint64_t offset = 0;
};
Page inspect(TIFF* tif) {
    Page page;
    require(TIFFGetField(tif, TIFFTAG_IMAGEWIDTH, &page.width) &&
            TIFFGetField(tif, TIFFTAG_IMAGELENGTH, &page.height) && page.width && page.height,
            "TIFF page has invalid dimensions");
    std::uint16_t samples = 0, planar = 0, orientation = 0, photo = 0, extras = 0;
    std::uint16_t* extraInfo = nullptr;
    TIFFGetFieldDefaulted(tif, TIFFTAG_SAMPLESPERPIXEL, &samples);
    TIFFGetFieldDefaulted(tif, TIFFTAG_BITSPERSAMPLE, &page.bits);
    TIFFGetFieldDefaulted(tif, TIFFTAG_SAMPLEFORMAT, &page.sampleFormat);
    TIFFGetFieldDefaulted(tif, TIFFTAG_COMPRESSION, &page.compression);
    require(page.compression == COMPRESSION_NONE || page.compression == COMPRESSION_LZW ||
            page.compression == COMPRESSION_PACKBITS || page.compression == COMPRESSION_DEFLATE ||
            page.compression == COMPRESSION_ADOBE_DEFLATE,
            "Unsupported TIFF compression; expected uncompressed, LZW, PackBits or Deflate");
    TIFFGetFieldDefaulted(tif, TIFFTAG_PLANARCONFIG, &planar);
    TIFFGetFieldDefaulted(tif, TIFFTAG_ORIENTATION, &orientation);
    require(TIFFGetField(tif, TIFFTAG_PHOTOMETRIC, &photo), "TIFF page lacks grayscale photometric metadata");
    TIFFGetFieldDefaulted(tif, TIFFTAG_EXTRASAMPLES, &extras, &extraInfo);
    require(samples == 1 && extras == 0 && (planar == PLANARCONFIG_CONTIG || planar == PLANARCONFIG_SEPARATE),
            "Only single-channel grayscale TIFF pages are supported");
    require(orientation == ORIENTATION_TOPLEFT, "Unsupported TIFF orientation; no implicit axis flip is allowed");
    require(photo == PHOTOMETRIC_MINISBLACK || photo == PHOTOMETRIC_MINISWHITE,
            "Only grayscale TIFF photometric layouts are supported");
    require((page.sampleFormat == SAMPLEFORMAT_UINT && (page.bits == 8 || page.bits == 16 || page.bits == 32)) ||
            (page.sampleFormat == SAMPLEFORMAT_IEEEFP && (page.bits == 32 || page.bits == 64)),
            "Unsupported TIFF sample type; expected uint8, uint16, uint32, float32 or float64");
    std::uint32_t subfile = 0, depth = 1, tileDepth = 1;
    TIFFGetFieldDefaulted(tif, TIFFTAG_SUBFILETYPE, &subfile);
    TIFFGetFieldDefaulted(tif, TIFFTAG_IMAGEDEPTH, &depth);
    TIFFGetFieldDefaulted(tif, TIFFTAG_TILEDEPTH, &tileDepth);
    require(subfile == 0 && depth == 1 && tileDepth == 1,
            "Reduced images, masks or 3D TIFF tiles are not supported");
    std::uint16_t subCount = 0; std::uint64_t* subOffsets = nullptr;
    require(!TIFFGetField(tif, TIFFTAG_SUBIFD, &subCount, &subOffsets) || subCount == 0,
            "TIFF SubIFDs require an explicit volume selection");
    const auto sampleBytes = static_cast<std::size_t>(page.bits / 8);
    const auto rowBytes = checkedMultiply(page.width, sampleBytes);
    page.tiled = TIFFIsTiled(tif) != 0;
    if (page.tiled) {
        require(TIFFGetField(tif, TIFFTAG_TILEWIDTH, &page.tileWidth) &&
                TIFFGetField(tif, TIFFTAG_TILELENGTH, &page.tileHeight) && page.tileWidth && page.tileHeight,
                "Invalid TIFF tile dimensions");
        page.scratchBytes = checkedMultiply(checkedMultiply(page.tileWidth, page.tileHeight), sampleBytes);
        require(TIFFTileSize64(tif) == page.scratchBytes, "Unexpected TIFF decoded tile layout");
        const auto across = (static_cast<std::uint64_t>(page.width) + page.tileWidth - 1) / page.tileWidth;
        const auto down = (static_cast<std::uint64_t>(page.height) + page.tileHeight - 1) / page.tileHeight;
        page.striles = TIFFNumberOfTiles(tif);
        require(page.striles == checkedMultiply(across, down), "TIFF tile count does not match image dimensions");
    } else {
        std::uint32_t rowsPerStrip = 0;
        TIFFGetFieldDefaulted(tif, TIFFTAG_ROWSPERSTRIP, &rowsPerStrip);
        require(rowsPerStrip > 0, "Invalid TIFF rows per strip");
        page.scratchBytes = rowBytes;
        require(TIFFScanlineSize64(tif) == rowBytes, "Unexpected TIFF decoded scanline layout");
        page.striles = TIFFNumberOfStrips(tif);
        require(page.striles == (static_cast<std::uint64_t>(page.height) + rowsPerStrip - 1) / rowsPerStrip,
                "TIFF strip count does not match image dimensions");
    }
    require(page.scratchBytes <= static_cast<std::size_t>(std::numeric_limits<tmsize_t>::max()),
            "TIFF decode buffer exceeds libtiff integer range");
    for (std::size_t i = 0; i < page.striles; ++i) {
        int error = 0;
        const auto bytes = TIFFGetStrileByteCountWithErr(tif, static_cast<std::uint32_t>(i), &error);
        require(!error && bytes > 0 && bytes <= std::numeric_limits<std::size_t>::max(), "Invalid TIFF strile byte count");
        page.encodedBytes = std::max(page.encodedBytes, static_cast<std::size_t>(bytes));
    }
    page.offset = TIFFCurrentDirOffset(tif);
    return page;
}
std::size_t positiveDescriptionInteger(const std::string& value) {
    require(!value.empty() && std::all_of(value.begin(), value.end(), [](unsigned char c) { return c >= '0' && c <= '9'; }),
            "Invalid ImageJ dimension metadata");
    return std::stoull(value);
}
void checkDescription(const std::string& description, std::size_t pages, std::size_t height, std::size_t width) {
    const auto first = description.find_first_not_of(" \r\n\t");
    if (first == std::string::npos) return;
    if (description.find("<OME") != std::string::npos || description.compare(first, 5, "<?xml") == 0)
        throw std::invalid_argument("OME axes require explicit volume selection; implicit flattening is not allowed");
    if (description.compare(first, 7, "ImageJ=") == 0) {
        std::istringstream lines(description); std::string line;
        while (std::getline(lines, line)) {
            if (!line.empty() && line.back() == '\r') line.pop_back();
            const auto equal = line.find('='); if (equal == std::string::npos) continue;
            const auto key = line.substr(0, equal), value = line.substr(equal + 1);
            if (key == "channels" || key == "frames")
                require(positiveDescriptionInteger(value) == 1, "ImageJ channel or time axes must be selected explicitly");
            if (key == "images" || key == "slices")
                require(positiveDescriptionInteger(value) == pages, "ImageJ plane count differs from TIFF directories");
        }
    } else if (description[first] == '{') {
        YAML::Node metadata;
        try { metadata = YAML::Load(description); }
        catch (const YAML::Exception&) { throw std::invalid_argument("Malformed shaped TIFF metadata"); }
        require(metadata.IsMap(), "Malformed shaped TIFF metadata");
        if (metadata["axes"].IsDefined()) {
            const auto axes = metadata["axes"].as<std::string>();
            require(axes == "ZYX" || (axes == "YX" && pages == 1), "Shaped TIFF axes must be ZYX or a single YX plane");
        }
        if (metadata["shape"].IsDefined()) {
            const auto shape = metadata["shape"];
            require(shape.IsSequence() && (shape.size() == 3 || (shape.size() == 2 && pages == 1)),
                    "Shaped TIFF has unsupported dimensions");
            const auto offset = shape.size() == 3 ? 1 : 0;
            require((!offset || shape[0].as<std::size_t>() == pages) &&
                    shape[offset].as<std::size_t>() == height && shape[offset + 1].as<std::size_t>() == width,
                    "Shaped TIFF dimensions differ from directories");
        }
    }
}
template<class T> double sample(const unsigned char* bytes) {
    T value; std::memcpy(&value, bytes, sizeof value); return static_cast<double>(value);
}
double decode(const unsigned char* bytes, const Page& page) {
    if (page.sampleFormat == SAMPLEFORMAT_IEEEFP)
        return page.bits == 32 ? sample<float>(bytes) : sample<double>(bytes);
    if (page.bits == 8) return sample<std::uint8_t>(bytes);
    if (page.bits == 16) return sample<std::uint16_t>(bytes);
    return sample<std::uint32_t>(bytes);
}
}  // namespace

static Volume loadTiffImpl(const std::filesystem::path& path, std::size_t limitBytes, std::string* dtype) {
    if (limitBytes < 4096) throw std::length_error("TIFF input memory limit is too small for metadata");
    const auto initialSize = std::filesystem::file_size(path);
    const auto initialTime = std::filesystem::last_write_time(path);
    ErrorState error;
    auto tif = open(path, std::min<std::size_t>(limitBytes / 2, 64 * MiB), error);
    std::vector<Page> pages;
    std::set<std::uint64_t> visited;
    std::string description;
    std::size_t largestScratch = 0, largestEncoded = 0, largestStriles = 0;
    for (;;) {
        const auto page = inspect(tif.get());
        checkWarnings(error);
        require(visited.insert(page.offset).second, "TIFF directory chain contains a cycle");
        if (!pages.empty())
            require(page.width == pages[0].width && page.height == pages[0].height &&
                    page.bits == pages[0].bits && page.sampleFormat == pages[0].sampleFormat,
                    "TIFF pages have inconsistent dimensions or sample types");
        else {
            char* value = nullptr;
            if (TIFFGetField(tif.get(), TIFFTAG_IMAGEDESCRIPTION, &value) && value) description = value;
        }
        pages.push_back(page);
        const auto bookkeeping = checkedAdd(checkedMultiply(pages.size(), sizeof(Page) * 4 + 128), description.size());
        if (bookkeeping > limitBytes / 2) throw std::length_error("TIFF metadata exceeds input memory limit");
        const auto pixels = checkedMultiply(checkedMultiply(pages.size(), page.height), page.width);
        if (checkedMultiply(pixels, sizeof(double)) > limitBytes)
            throw std::length_error("Decoded TIFF volume exceeds input memory limit");
        largestScratch = std::max(largestScratch, page.scratchBytes);
        largestEncoded = std::max(largestEncoded, page.encodedBytes);
        largestStriles = std::max(largestStriles, page.striles);
        if (TIFFLastDirectory(tif.get())) break;
        require(TIFFReadDirectory(tif.get()) != 0, "Could not read complete TIFF directory chain");
        checkWarnings(error);
    }
    checkDescription(description, pages.size(), pages[0].height, pages[0].width);
    if (dtype) {
        const std::uint16_t endian = 1;
        const char order = *reinterpret_cast<const unsigned char*>(&endian) == 1 ? '<' : '>';
        *dtype = std::string(1, pages[0].bits == 8 ? '|' : order)
            + (pages[0].sampleFormat == SAMPLEFORMAT_UINT ? "u" : "f") + std::to_string(pages[0].bits / 8);
    }
    const auto pixels = checkedMultiply(checkedMultiply(pages.size(), pages[0].height), pages[0].width);
    const auto outputBytes = checkedMultiply(pixels, sizeof(double));
    // Keep codec state and one directory allocation bounded by libtiff itself.
    // Raw compressed data and codec tables remain internal; no source volume or
    // converted temporary plane is held beside the destination double image.
    const auto internalLimit = checkedAdd(checkedAdd(largestEncoded, checkedMultiply(largestStriles, 32)), 8 * MiB);
    const auto bookkeeping = checkedAdd(checkedMultiply(pages.size(), sizeof(Page) * 4 + 128), description.size());
    const auto estimate = checkedAdd(checkedAdd(outputBytes, largestScratch), checkedAdd(internalLimit, bookkeeping));
    if (estimate > limitBytes) throw std::length_error("Decoded TIFF and bounded decoder memory exceed input limit");
    tif.reset();
    tif = open(path, internalLimit, error);
    Volume result;
    result.shapeZYX = {pages.size(), pages[0].height, pages[0].width};
    result.values.resize(pixels);
    std::vector<unsigned char> scratch(largestScratch);
    for (std::size_t z = 0; z < pages.size(); ++z) {
        const auto& page = pages[z];
        require(TIFFSetSubDirectory(tif.get(), page.offset) != 0, "Could not reopen TIFF slice directory");
        const auto actual = inspect(tif.get());
        checkWarnings(error);
        require(actual.width == page.width && actual.height == page.height && actual.bits == page.bits &&
                actual.sampleFormat == page.sampleFormat && actual.tiled == page.tiled &&
                actual.compression == page.compression &&
                actual.scratchBytes == page.scratchBytes && actual.tileWidth == page.tileWidth &&
                actual.tileHeight == page.tileHeight && actual.striles == page.striles,
                "TIFF metadata changed during image loading");
        const auto bytes = static_cast<std::size_t>(page.bits / 8);
        const auto plane = checkedMultiply(z, checkedMultiply(page.height, page.width));
        if (!page.tiled) {
            for (std::uint32_t y = 0; y < page.height; ++y) {
                if (TIFFReadScanline(tif.get(), scratch.data(), y, 0) != 1)
                    throw std::runtime_error("Could not decode complete TIFF scanline: " + error.message);
                checkWarnings(error);
                for (std::uint32_t x = 0; x < page.width; ++x)
                    result.values[plane + static_cast<std::size_t>(y) * page.width + x] = decode(scratch.data() + x * bytes, page);
            }
        } else {
            for (std::uint64_t y = 0; y < page.height; y += page.tileHeight) {
                for (std::uint64_t x = 0; x < page.width; x += page.tileWidth) {
                    const auto index = TIFFComputeTile(tif.get(), static_cast<std::uint32_t>(x), static_cast<std::uint32_t>(y), 0, 0);
                    if (TIFFReadEncodedTile(tif.get(), index, scratch.data(), static_cast<tmsize_t>(page.scratchBytes)) !=
                            static_cast<tmsize_t>(page.scratchBytes))
                        throw std::runtime_error("Could not decode complete TIFF tile: " + error.message);
                    checkWarnings(error);
                    for (std::uint64_t dy = 0; dy < std::min<std::uint64_t>(page.tileHeight, page.height - y); ++dy)
                        for (std::uint64_t dx = 0; dx < std::min<std::uint64_t>(page.tileWidth, page.width - x); ++dx)
                            result.values[plane + (y + dy) * page.width + x + dx] =
                                decode(scratch.data() + (dy * page.tileWidth + dx) * bytes, page);
                }
            }
        }
    }
    if (std::filesystem::file_size(path) != initialSize || std::filesystem::last_write_time(path) != initialTime)
        throw std::runtime_error("TIFF file changed during image loading");
    return result;
}

Volume loadTiff(const std::filesystem::path& path, std::size_t limitBytes) {
    return loadTiffImpl(path, limitBytes, nullptr);
}
TiffWithDigest loadTiffWithDigest(const std::filesystem::path& path, std::size_t limitBytes) {
    constexpr std::size_t bufferBytes = 65536;
    if (limitBytes <= bufferBytes) throw std::length_error("Typed TIFF digest buffer exceeds input memory limit");
    TiffWithDigest result;
    result.image = loadTiffImpl(path, limitBytes - bufferBytes, &result.dtype);
    CC_SHA256_CTX context; CC_SHA256_Init(&context);
    const auto& shape = result.image.shapeZYX;
    const auto prefix = "((" + std::to_string(shape[0]) + ", " + std::to_string(shape[1]) + ", " + std::to_string(shape[2]) + "), '" + result.dtype + "')";
    CC_SHA256_Update(&context, prefix.data(), static_cast<CC_LONG>(prefix.size()));
    std::array<unsigned char, bufferBytes> bytes{};
    std::size_t used = 0;
    const auto append = [&](const auto value) {
        if (used + sizeof value > bytes.size()) { CC_SHA256_Update(&context, bytes.data(), static_cast<CC_LONG>(used)); used = 0; }
        std::memcpy(bytes.data()+used, &value, sizeof value); used += sizeof value;
    };
    for (const double value : result.image.values) {
        // All supported finite uint32 and float32 values are exactly representable
        // as double and convert back with their original bits, including -0.
        // Never invent an original NaN payload after a floating conversion.
        require(std::isfinite(value), "Nonfinite TIFF sample cannot be bound to a scientific review");
        if (result.dtype.substr(1)=="u1") append(static_cast<std::uint8_t>(value));
        else if (result.dtype.substr(1)=="u2") append(static_cast<std::uint16_t>(value));
        else if (result.dtype.substr(1)=="u4") append(static_cast<std::uint32_t>(value));
        else if (result.dtype.substr(1)=="f4") append(static_cast<float>(value));
        else append(value);
    }
    if (used) CC_SHA256_Update(&context, bytes.data(), static_cast<CC_LONG>(used));
    std::array<unsigned char, CC_SHA256_DIGEST_LENGTH> digest{}; CC_SHA256_Final(digest.data(), &context);
    const char* hex="0123456789abcdef";for(unsigned char byte:digest){result.arraySha256+=hex[byte>>4];result.arraySha256+=hex[byte&15];}
    return result;
}
}
