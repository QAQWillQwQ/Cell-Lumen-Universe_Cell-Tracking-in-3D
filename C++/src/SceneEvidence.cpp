#include "SceneEvidence.hpp"
#include "SceneNumerics.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdint>
#include <limits>
#include <map>
#include <memory>
#include <numeric>
#include <regex>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace celluniverse::scene {
namespace {
using Matrix = Eigen::MatrixXd;
using Vector = Eigen::VectorXd;
using Vec3 = Eigen::Vector3d;
using Mat3 = Eigen::Matrix3d;
using Key = std::vector<std::string>;
constexpr double epsilon = std::numeric_limits<double>::epsilon();
constexpr std::uint64_t defaultBudget = 512ULL * 1024 * 1024;

YAML::Node sequence() { return YAML::Node(YAML::NodeType::Sequence); }
YAML::Node real(double value) {
    YAML::Node result(value);
    result.SetTag("tag:yaml.org,2002:float");
    return result;
}
YAML::Node text(const std::string& value) {
    YAML::Node result(value);
    result.SetTag("tag:yaml.org,2002:str");
    return result;
}
void require(bool condition, const char* message) {
    if (!condition) throw std::invalid_argument(message);
}
bool present(const YAML::Node& node) { return node.IsDefined() && !node.IsNull(); }
bool isBoolean(const YAML::Node& node) {
    if (!node.IsScalar() || node.Tag() == "!" || node.Tag() == "tag:yaml.org,2002:str") return false;
    const auto text = node.Scalar();
    return text == "true" || text == "false" || text == "True" || text == "False" ||
           text == "TRUE" || text == "FALSE" || text == "yes" || text == "Yes" ||
           text == "YES" || text == "no" || text == "No" || text == "NO" ||
           text == "on" || text == "On" || text == "ON" || text == "off" ||
           text == "Off" || text == "OFF";
}
bool stringScalar(const YAML::Node& node) {
    if (!node.IsScalar()) return false;
    const auto tag = node.Tag();
    if (tag == "!" || tag == "tag:yaml.org,2002:str") return true;
    if (tag != "?" && !tag.empty()) return false;
    if (isBoolean(node)) return false;
    const auto text = node.Scalar();
    // Resolve plain scalars like the YAML reader at the Python boundary. A
    // quoted numeric plan name remains a string and is valid.
    static const std::regex numeric(
        "([+-]?(0b[01_]+|0[0-7_]+|0|[1-9][0-9_]*|0x[0-9a-fA-F_]+|[1-9][0-9_]*(:[0-5]?[0-9])+)|"
        "[+-]?[0-9][0-9_]*[.][0-9_]*([eE][+-][0-9]+)?|[.][0-9][0-9_]*([eE][+-][0-9]+)?|"
        "[+-]?[0-9][0-9_]*(:[0-5]?[0-9])+[.][0-9_]*|[+-]?[.](inf|Inf|INF)|[.](nan|NaN|NAN))");
    static const std::regex boolean("(yes|Yes|YES|no|No|NO|on|On|ON|off|Off|OFF)");
    static const std::regex date(
        "([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}"
        "([Tt]|[ \\t]+)[0-9]{1,2}:[0-9]{2}:[0-9]{2}([.][0-9]*)?"
        "([ \\t]*(Z|[-+][0-9]{1,2}(:[0-9]{2})?))?)");
    return !std::regex_match(text, numeric) && !std::regex_match(text, boolean) &&
           !std::regex_match(text, date);
}
double number(const YAML::Node& node) {
    require(node.IsScalar(), "Expected numeric scalar");
    if (isBoolean(node)) {
        const auto text = node.Scalar();
        return text == "true" || text == "True" || text == "TRUE" || text == "yes" ||
               text == "Yes" || text == "YES" || text == "on" || text == "On" || text == "ON" ? 1. : 0.;
    }
    return node.as<double>();
}
Vec3 vector3(const YAML::Node& node, const char* message) {
    require(node.IsSequence() && node.size() == 3, message);
    return {number(node[0]), number(node[1]), number(node[2])};
}
Mat3 matrix3(const YAML::Node& node) {
    require(node.IsSequence() && node.size() == 3,
            "Bodies need finite XYZ centers and 3 by 3 shape matrices");
    Mat3 result;
    for (int row = 0; row < 3; ++row) {
        require(node[row].IsSequence() && node[row].size() == 3,
                "Bodies need finite XYZ centers and 3 by 3 shape matrices");
        for (int col = 0; col < 3; ++col) result(row, col) = number(node[row][col]);
    }
    return result;
}
std::string hexDouble(double value) {
    if (value == 0.) return "0x0.0p+0";
    char result[96];
    std::snprintf(result, sizeof result, "%.13a", value);
    return result;
}
Key bodyKey(const YAML::Node& body) {
    const Vec3 center = vector3(body["center_xyz"], "Expected XYZ center");
    const Mat3 shape = matrix3(body["shape_matrix"]);
    Key result;
    result.reserve(12);
    for (int i = 0; i < 3; ++i) result.push_back(hexDouble(center[i]));
    for (int row = 0; row < 3; ++row)
        for (int col = 0; col < 3; ++col) result.push_back(hexDouble(shape(row, col)));
    return result;
}
void validateBody(const YAML::Node& body) {
    const Vec3 center = vector3(body["center_xyz"],
        "Bodies need finite XYZ centers and 3 by 3 shape matrices");
    const Mat3 shape = matrix3(body["shape_matrix"]);
    require(center.allFinite() && shape.allFinite(),
            "Bodies need finite XYZ centers and 3 by 3 shape matrices");
    for (int row = 0; row < 3; ++row)
        for (int col = 0; col < 3; ++col)
            require(std::abs(shape(row, col) - shape(col, row)) <=
                        1e-12 + 1e-10 * std::abs(shape(col, row)),
                    "Shape matrices must be symmetric positive definite");
    require(symmetricEigenvalues(shape)[0] > 0.,
            "Shape matrices must be symmetric positive definite");
}
std::uint64_t positiveInteger(const YAML::Node& node, std::uint64_t fallback,
                              const char* message) {
    if (!node.IsDefined()) return fallback;
    require(node.IsScalar() && !isBoolean(node), message);
    require((node.Tag().empty() || node.Tag() == "?" || node.Tag() == "tag:yaml.org,2002:int") &&
            std::regex_match(node.Scalar(), std::regex("[+]?[0-9]+")), message);
    const auto value = node.as<std::uint64_t>();
    require(value > 0, message);
    return value;
}
std::uint64_t checkedProduct(const std::array<std::uint64_t, 3>& values) {
    unsigned __int128 result = 1;
    for (auto value : values) result *= value;
    if (result > std::numeric_limits<std::uint64_t>::max())
        throw std::overflow_error("Scene coordinate product exceeds integer range");
    return static_cast<std::uint64_t>(result);
}
std::uint64_t memoryEstimate(std::uint64_t chunk, std::uint64_t blocks,
                             std::uint64_t columns, std::uint64_t scenes) {
    using Wide = unsigned __int128;
    const Wide value = 8 * (Wide(chunk) * (40 + Wide(8) * columns) +
        Wide(blocks) * (Wide(3) * columns + Wide(2) * scenes + 12) +
        Wide(12) * columns * columns);
    const Wide estimate = (5 * value + 3) / 4;
    if (estimate > std::numeric_limits<std::uint64_t>::max())
        throw std::overflow_error("Scene memory estimate exceeds integer range");
    return static_cast<std::uint64_t>(estimate);
}
YAML::Node integers(const std::array<std::uint64_t, 3>& value) {
    auto result = sequence();
    for (auto v : value) result.push_back(v);
    return result;
}
YAML::Node vectorNode(const Vector& value) {
    auto result = sequence();
    for (Eigen::Index i = 0; i < value.size(); ++i) result.push_back(real(value[i]));
    return result;
}
YAML::Node statusResult(const YAML::Node& common, const std::string& status,
                         const std::string& reason = {}) {
    auto result = YAML::Clone(common);
    result["status"] = status;
    if (!reason.empty()) result["reason"] = reason;
    return result;
}
std::string idString(const YAML::Node& node) {
    if (!node.IsDefined()) return "";
    if (node.IsNull()) return "None";
    if (isBoolean(node)) return number(node) == 0. ? "False" : "True";
    require(node.IsScalar(), "Expected scalar cell_id");
    return node.Scalar();
}

// NumPy's contiguous double reduction uses pairwise blocks of 128 values.
// Matching the reduction order reduces avoidable differences near decision gates.
double pairwiseSum(const double* data, std::size_t count) {
    if (count < 8) {
        double result = -0.;
        for (std::size_t i = 0; i < count; ++i) result += data[i];
        return result;
    }
    if (count <= 128) {
        std::array<double, 8> sums;
        for (std::size_t j = 0; j < 8; ++j) sums[j] = data[j];
        std::size_t i = 8;
        for (; i + 7 < count; i += 8)
            for (std::size_t j = 0; j < 8; ++j) sums[j] += data[i + j];
        double result = ((sums[0] + sums[1]) + (sums[2] + sums[3])) +
                        ((sums[4] + sums[5]) + (sums[6] + sums[7]));
        for (; i < count; ++i) result += data[i];
        return result;
    }
    std::size_t middle = count / 2;
    middle -= middle % 8;
    return pairwiseSum(data, middle) + pairwiseSum(data + middle, count - middle);
}
double sum(const Vector& value) {
    return pairwiseSum(value.data(), static_cast<std::size_t>(value.size()));
}
struct Body {
    // YAML::Node::operator= mutates its referenced tree. Keeping a Node directly
    // in a sortable value would let std::sort swap the caller's geometry rather
    // than just reorder these records. The immutable shared handle has ordinary
    // value assignment and is only dereferenced for optional source metadata.
    std::shared_ptr<const YAML::Node> source;
    Key key;
    Vec3 center;
    Mat3 shape;
};
Body bodyRecord(const YAML::Node& node) {
    return {std::make_shared<const YAML::Node>(node), bodyKey(node), vector3(node["center_xyz"], "Expected XYZ center"),
            matrix3(node["shape_matrix"])};
}
using Bodies = std::vector<Body>;
Bodies sortedBodies(const YAML::Node& nodes) {
    Bodies result;
    result.reserve(nodes.size());
    for (const auto& node : nodes) result.push_back(bodyRecord(node));
    std::stable_sort(result.begin(), result.end(),
        [](const Body& a, const Body& b) { return a.key < b.key; });
    return result;
}
Matrix selectColumns(const Matrix& matrix, const std::vector<Eigen::Index>& indices) {
    Matrix result(matrix.rows(), static_cast<Eigen::Index>(indices.size()));
    for (std::size_t i = 0; i < indices.size(); ++i) result.col(i) = matrix.col(indices[i]);
    return result;
}
Matrix selectRows(const Matrix& matrix, const std::vector<int>& folds, int fold) {
    const auto count = std::count(folds.begin(), folds.end(), fold);
    Matrix result(count, matrix.cols());
    Eigen::Index next = 0;
    for (std::size_t i = 0; i < folds.size(); ++i)
        if (folds[i] == fold) result.row(next++) = matrix.row(i);
    return result;
}
struct Chunk {
    Matrix xyz;
    Vector raw;
};
struct Designed {
    Matrix matrix;
    std::vector<std::size_t> index;
    std::vector<int> folds;
};
}  // namespace

GeometryKey geometryKey(const YAML::Node& cells) {
    require(cells.IsSequence(), "Expected a sequence of bodies");
    GeometryKey result;
    result.reserve(cells.size());
    for (const auto& cell : cells) result.push_back(bodyKey(cell));
    std::sort(result.begin(), result.end());
    return result;
}

bool isSceneName(const YAML::Node& node) {
    return stringScalar(node) && !node.as<std::string>().empty();
}

double sceneExtent(const YAML::Node& options) {
    const auto value = options["extent"];
    if (!value.IsDefined()) return 2.;
    require(value.IsScalar() && !stringScalar(value), "Extent must be a numeric scalar");
    return number(value);
}

void validateSceneInputs(const Volume& image, const YAML::Node& plans,
                         const YAML::Node& neighbors, const YAML::Node& spacing,
                         double extent) {
    require(std::all_of(image.shapeZYX.begin(), image.shapeZYX.end(),
                       [](std::size_t n) { return n > 0; }),
            "Expected nonempty real numeric ZYX image");
    const auto count = checkedProduct({image.shapeZYX[0], image.shapeZYX[1], image.shapeZYX[2]});
    require(count == image.values.size(), "Image values do not match ZYX shape");
    const Vec3 scales = vector3(spacing, "Expected three finite positive XYZ spacings");
    require(scales.allFinite() && (scales.array() > 0.).all(),
            "Expected three finite positive XYZ spacings");
    require(std::isfinite(extent) && extent > 0., "Extent must be finite and positive");
    require(plans.IsMap() && plans.size() > 0,
            "Plans must be a nonempty dictionary with nonempty string names");
    require(neighbors.IsSequence(), "Neighbors must be a sequence");
    std::size_t bodies = 0;
    for (const auto& plan : plans) {
        require(isSceneName(plan.first),
                "Plans must be a nonempty dictionary with nonempty string names");
        require(plan.second.IsSequence(), "Scene bodies must be a sequence");
        bodies += plan.second.size();
        for (const auto& body : plan.second) validateBody(body);
    }
    require(bodies > 0, "At least one scene body is needed to define shared support");
    for (const auto& body : neighbors) validateBody(body);
}

YAML::Node scoreScenes(const Volume& image, const YAML::Node& plansInput,
                       const YAML::Node& neighborsInput, const YAML::Node& spacingInput,
                       const YAML::Node& options) {
    std::string background = "quadratic", templ = "smooth";
    try {
        if (options["background"].IsDefined()) background = options["background"].as<std::string>();
        if (options["template"].IsDefined()) templ = options["template"].as<std::string>();
        require((background == "constant" || background == "affine" || background == "quadratic") &&
                    (templ == "mask" || templ == "smooth"),
                "Unsupported background or body template");
        const auto budget = positiveInteger(options["memory_budget_bytes"], defaultBudget,
            "Memory budget must be a positive integer number of bytes");
        const auto chunkLimit = positiveInteger(options["chunk_voxels"], 8192,
            "Chunk size must be a positive integer number of voxels");
        const double extent = sceneExtent(options);
        validateSceneInputs(image, plansInput, neighborsInput, spacingInput, extent);
        const Vec3 spacing = vector3(spacingInput, "Expected three finite positive XYZ spacings");
        std::map<std::string, Bodies> plans;
        for (const auto& plan : plansInput)
            plans.emplace(plan.first.as<std::string>(), sortedBodies(plan.second));
        const Bodies neighbors = sortedBodies(neighborsInput);
        Bodies bodies;
        for (const auto& [name, cells] : plans) bodies.insert(bodies.end(), cells.begin(), cells.end());

        Vec3 lower = Vec3::Constant(std::numeric_limits<double>::infinity());
        Vec3 upper = Vec3::Constant(-std::numeric_limits<double>::infinity());
        for (const auto& body : bodies) {
            const Vec3 width = extent * body.shape.diagonal().cwiseSqrt();
            const Vec3 a = body.center - width, b = body.center + width;
            require(width.allFinite() && a.allFinite() && b.allFinite(),
                    "Geometry and extent exceed finite ROI coordinates");
            lower = lower.cwiseMin(a);
            upper = upper.cwiseMax(b);
        }
        const std::array<std::uint64_t, 3> bounds{
            image.shapeZYX[2], image.shapeZYX[1], image.shapeZYX[0]};
        std::array<std::uint64_t, 3> lo{}, hi{}, size{}, blockLo{}, blockShape{};
        bool empty = false;
        for (int axis = 0; axis < 3; ++axis) {
            const double bound = static_cast<double>(bounds[axis]);
            lo[axis] = static_cast<std::uint64_t>(std::floor(std::clamp(lower[axis], 0., bound)));
            hi[axis] = static_cast<std::uint64_t>(std::clamp(
                std::ceil(std::clamp(upper[axis], -1., bound)) + 1., 0., bound));
            empty |= hi[axis] <= lo[axis];
        }
        YAML::Node common;
        common["background"] = background;
        common["template"] = templ;
        common["extent"] = real(extent);
        common["roi_lo"] = integers(lo);
        common["roi_hi"] = integers(hi);
        common["memory_budget_bytes"] = budget;
        common["implementation"] = "all_voxel_chunked_shared_QR_v1";
        if (empty) return statusResult(common, "outside_image");

        const double maxSpacing = spacing.maxCoeff();
        const Vec3 relativeSpacing = spacing / maxSpacing;
        for (int axis = 0; axis < 3; ++axis) {
            size[axis] = hi[axis] - lo[axis];
            blockLo[axis] = static_cast<std::uint64_t>(std::floor(lo[axis] * relativeSpacing[axis] / 2.));
            const auto blockHi = static_cast<std::uint64_t>(std::floor((hi[axis] - 1) * relativeSpacing[axis] / 2.));
            blockShape[axis] = blockHi - blockLo[axis] + 1;
        }
        const std::uint64_t blocks = checkedProduct(blockShape), voxels = checkedProduct(size);
        Bodies possible;
        for (const auto& body : neighbors) {
            const Vec3 width = (templ == "smooth" ? 2. : 1.) * body.shape.diagonal().cwiseSqrt();
            bool outside = false;
            for (int axis = 0; axis < 3; ++axis)
                outside |= body.center[axis] + width[axis] < lo[axis] ||
                           body.center[axis] - width[axis] > hi[axis];
            if (!outside) possible.push_back(body);
        }
        std::map<Key, Body> unique;
        for (const auto& body : possible) unique.insert_or_assign(body.key, body);
        for (const auto& body : bodies) unique.insert_or_assign(body.key, body);
        Bodies cells;
        std::map<Key, std::size_t> keyIndex;
        for (const auto& [key, body] : unique) {
            keyIndex.emplace(key, cells.size());
            cells.push_back(body);
        }
        const Eigen::Index perBody = templ == "smooth" ? 2 : 1;
        const Eigen::Index bgCols = background == "constant" ? 1 : background == "affine" ? 4 : 10;
        const Eigen::Index columns = bgCols + perBody * static_cast<Eigen::Index>(cells.size()) + 1;
        const std::uint64_t chunkSize = std::min(chunkLimit, voxels);
        const std::uint64_t estimate = memoryEstimate(chunkSize, blocks, columns, plans.size());
        common["estimated_peak_bytes"] = estimate;
        common["chunk_voxels"] = chunkSize;
        common["memory_estimate_scope"] = "Additional scorer arrays: chunk design and QR work, full block aggregates, block errors, fit work; 25 percent allowance; caller image excluded";
        if (estimate > budget) {
            auto result = statusResult(common, "resource_limit",
                "Estimated chunk and block working memory exceeds configured budget");
            result["voxels"] = voxels;
            result["block_upper_bound"] = blocks;
            result["neighbor_upper_bound"] = possible.size();
            return result;
        }
        auto chunkAt = [&](std::uint64_t begin) {
            const auto count = std::min(chunkSize, voxels - begin);
            Chunk result{Matrix(count, 3), Vector(count)};
            for (std::uint64_t i = 0; i < count; ++i) {
                const auto id = begin + i;
                const std::uint64_t x = id % size[0] + lo[0];
                const std::uint64_t y = (id / size[0]) % size[1] + lo[1];
                const std::uint64_t z = id / (size[0] * size[1]) + lo[2];
                result.xyz.row(i) << static_cast<double>(x), static_cast<double>(y), static_cast<double>(z);
                result.raw[i] = image.values[(z * image.shapeZYX[1] + y) * image.shapeZYX[2] + x];
            }
            return result;
        };
        double total = 0., mean = 0., m2 = 0., rawScale = 1.;
        for (std::uint64_t begin = 0; begin < voxels; begin += chunkSize) {
            const Chunk chunk = chunkAt(begin);
            require(chunk.raw.allFinite(), "Nonfinite image samples in shared support");
            const double count = static_cast<double>(chunk.raw.size());
            const double partMean = sum(chunk.raw) / count;
            const double delta = partMean - mean, next = total + count;
            const Vector squared = (chunk.raw.array() - partMean).square().matrix();
            m2 += sum(squared) + delta * delta * total * count / next;
            mean += delta * count / next;
            total = next;
            rawScale = std::max(rawScale, chunk.raw.cwiseAbs().maxCoeff());
        }
        const double sd = std::sqrt(m2 / total);
        if (!std::isfinite(mean) || !std::isfinite(sd) || !std::isfinite(sd * sd))
            return statusResult(common, "fit_failed", "Finite image values exceed supported variance range");
        if (sd <= epsilon * rawScale * 16.) {
            auto result = statusResult(common, "flat_image");
            result["voxels"] = voxels;
            return result;
        }
        common["voxels"] = voxels;
        common["blocks"] = blocks;
        common["block_side_physical"] = maxSpacing <= std::numeric_limits<double>::max() / 2. ?
            real(2. * maxSpacing) : YAML::Node(YAML::NodeType::Null);
        common["block_side_relative_to_max_spacing"] = real(2.);
        std::vector<int> blockFolds(blocks);
        std::array<std::size_t, 2> foldBlocks{};
        for (std::uint64_t id = 0; id < blocks; ++id) {
            const auto bz = id % blockShape[2] + blockLo[2];
            const auto by = (id / blockShape[2]) % blockShape[1] + blockLo[1];
            const auto bx = id / (blockShape[2] * blockShape[1]) + blockLo[0];
            const int fold = static_cast<int>((bx + by + bz) % 2);
            blockFolds[id] = fold;
            ++foldBlocks[fold];
        }
        if (blocks < 4 || !foldBlocks[0] || !foldBlocks[1])
            return statusResult(common, "insufficient_blocks", "Missing validation partition");
        Vec3 center, radius;
        for (int axis = 0; axis < 3; ++axis) {
            center[axis] = (static_cast<double>(lo[axis]) + hi[axis] - 1.) / 2.;
            radius[axis] = std::max(static_cast<double>(hi[axis] - lo[axis]) / 2., 1.);
        }
        auto design = [&](const Chunk& chunk) {
            const auto count = static_cast<std::size_t>(chunk.raw.size());
            Designed result{Matrix(count, columns), std::vector<std::size_t>(count), std::vector<int>(count)};
            for (std::size_t i = 0; i < count; ++i) {
                const Vec3 normalized = (chunk.xyz.row(i).transpose() - center).cwiseQuotient(radius);
                const double x = normalized[0], y = normalized[1], z = normalized[2];
                result.matrix(i, 0) = 1.;
                if (bgCols >= 4) { result.matrix(i, 1) = x; result.matrix(i, 2) = y; result.matrix(i, 3) = z; }
                if (bgCols == 10) {
                    result.matrix(i, 4) = x * x; result.matrix(i, 5) = x * y; result.matrix(i, 6) = x * z;
                    result.matrix(i, 7) = y * y; result.matrix(i, 8) = y * z; result.matrix(i, 9) = z * z;
                }
                result.matrix(i, columns - 1) = (chunk.raw[i] - mean) / sd;
                std::array<std::uint64_t, 3> block{};
                for (int axis = 0; axis < 3; ++axis)
                    block[axis] = static_cast<std::uint64_t>(std::floor(chunk.xyz(i, axis) * relativeSpacing[axis] / 2.));
                result.index[i] = ((block[0] - blockLo[0]) * blockShape[1] + block[1] - blockLo[1]) * blockShape[2] + block[2] - blockLo[2];
                result.folds[i] = static_cast<int>((block[0] + block[1] + block[2]) % 2);
            }
            for (std::size_t i = 0; i < cells.size(); ++i)
                result.matrix.middleCols(bgCols + perBody * i, perBody) =
                    bodyColumns(chunk.xyz, cells[i].center, cells[i].shape, templ);
            return result;
        };
        Matrix sums = Matrix::Zero(blocks, columns);
        std::vector<std::uint64_t> counts(blocks, 0);
        std::array<Matrix, 2> qr;
        std::array<std::size_t, 2> trainingRows{};
        std::vector<bool> supported(cells.size(), false);
        Vector blockScratch(blocks);
        for (std::uint64_t begin = 0; begin < voxels; begin += chunkSize) {
            const auto d = design(chunkAt(begin));
            for (std::size_t i = 0; i < cells.size(); ++i)
                supported[i] = supported[i] || (d.matrix.middleCols(bgCols + perBody * i, perBody).array() != 0.).any();
            for (auto index : d.index) ++counts[index];
            for (Eigen::Index col = 0; col < columns; ++col) {
                blockScratch.setZero();
                for (std::size_t i = 0; i < d.index.size(); ++i) blockScratch[d.index[i]] += d.matrix(i, col);
                sums.col(col) += blockScratch;
            }
            for (int fold = 0; fold < 2; ++fold) {
                const Matrix selected = selectRows(d.matrix, d.folds, fold);
                trainingRows[fold] += selected.rows();
                if (!selected.rows()) continue;
                Matrix stack(qr[fold].rows() + selected.rows(), columns);
                if (qr[fold].rows()) stack.topRows(qr[fold].rows()) = qr[fold];
                stack.bottomRows(selected.rows()) = selected;
                qr[fold] = thinR(stack);
            }
        }
        if (std::any_of(counts.begin(), counts.end(), [](auto n) { return n == 0; }) ||
                std::accumulate(counts.begin(), counts.end(), std::uint64_t(0)) != voxels)
            throw std::runtime_error("Incomplete shared-support block accounting");
        Matrix blockDesign = sums;
        for (std::uint64_t i = 0; i < blocks; ++i) blockDesign.row(i) /= static_cast<double>(counts[i]);
        sums.resize(0, 0);
        auto cellColumns = [&](const Bodies& selected) {
            std::vector<Eigen::Index> columns;
            for (const auto& body : selected)
                for (Eigen::Index j = 0; j < perBody; ++j)
                    columns.push_back(bgCols + perBody * keyIndex.at(body.key) + j);
            return columns;
        };
        Bodies kept;
        for (const auto& body : possible) if (supported[keyIndex.at(body.key)]) kept.push_back(body);
        if (std::none_of(bodies.begin(), bodies.end(), [&](const Body& body) { return supported[keyIndex.at(body.key)]; }))
            return statusResult(common, "outside_image", "No scene body has support in image");
        const auto neighborColumns = cellColumns(kept);
        const Matrix bgBlock = blockDesign.leftCols(bgCols);
        const Vector yBlock = blockDesign.col(columns - 1);
        std::map<std::string, std::vector<Eigen::Index>> indices;
        std::map<std::string, std::array<FitResult, 2>> fits;
        YAML::Node results(YAML::NodeType::Map);
        for (const auto& [name, scene] : plans) {
            auto positive = neighborColumns;
            const auto sceneColumns = cellColumns(scene);
            positive.insert(positive.end(), sceneColumns.begin(), sceneColumns.end());
            indices.emplace(name, positive);
            const Matrix bf = selectColumns(blockDesign, positive);
            Matrix full(blocks, bgCols + static_cast<Eigen::Index>(positive.size()));
            full.leftCols(bgCols) = bgBlock;
            full.rightCols(positive.size()) = bf;
            const int rank = matrixRank(full);
            if (blocks <= static_cast<std::uint64_t>(rank + 1) ||
                    foldBlocks[0] <= static_cast<std::size_t>(rank + 1) ||
                    foldBlocks[1] <= static_cast<std::size_t>(rank + 1)) {
                auto result = statusResult(common, "insufficient_blocks",
                    "Too few physical blocks relative to fitted basis");
                result["failed_scene"] = text(name);
                result["rank"] = rank;
                return result;
            }
            for (int test = 0; test < 2; ++test) {
                const Matrix& r = qr[1 - test];
                fits[name][test] = fit(r.leftCols(bgCols), selectColumns(r, positive),
                                      r.col(columns - 1), trainingRows[1 - test]);
            }
            const auto fitted = fit(bgBlock, bf, yBlock);
            const Vector residual = (yBlock - bgBlock * fitted.background) - bf * fitted.weights;
            const double rss = residual.dot(residual);
            const double k = bgCols + perBody * (kept.size() + scene.size());
            const double base = static_cast<double>(blocks) * std::log(std::max(rss / blocks, epsilon));
            YAML::Node record;
            record["body_count"] = scene.size();
            record["block_rss"] = real(rss);
            record["conditional_bic"] = real(base + k * std::log(static_cast<double>(blocks)));
            record["selected_geometry_bic"] = real(base + (k + 9 * scene.size()) * std::log(static_cast<double>(blocks)));
            record["target_weights"] = scene.empty() ? sequence() :
                vectorNode(fitted.weights.tail(perBody * scene.size()));
            record["cv_fits"] = sequence();
            for (const auto& fittedFold : fits[name]) {
                YAML::Node fold;
                fold["background"] = vectorNode(fittedFold.background);
                fold["body_weights"] = vectorNode(fittedFold.weights);
                record["cv_fits"].push_back(fold);
            }
            results[name] = record;
        }
        std::map<std::string, Vector> errorBlocks;
        std::map<std::string, double> errorTotals;
        for (const auto& [name, scene] : plans) {
            errorBlocks.emplace(name, Vector::Zero(blocks));
            errorTotals[name] = 0.;
        }
        for (std::uint64_t begin = 0; begin < voxels; begin += chunkSize) {
            const auto d = design(chunkAt(begin));
            for (const auto& [name, scene] : plans) {
                Vector error(d.matrix.rows());
                for (int fold = 0; fold < 2; ++fold) {
                    const Matrix selected = selectRows(d.matrix, d.folds, fold);
                    const auto& fitted = fits[name][fold];
                    const Vector residual = (selected.col(columns - 1) -
                        selected.leftCols(bgCols) * fitted.background) -
                        selectColumns(selected, indices[name]) * fitted.weights;
                    Eigen::Index next = 0;
                    for (std::size_t i = 0; i < d.folds.size(); ++i) {
                        if (d.folds[i] != fold) continue;
                        error[i] = residual[next] * residual[next];
                        ++next;
                    }
                }
                errorTotals[name] += sum(error);
                blockScratch.setZero();
                for (std::size_t i = 0; i < d.index.size(); ++i) blockScratch[d.index[i]] += error[i];
                errorBlocks[name] += blockScratch;
            }
        }
        for (const auto& [name, scene] : plans) {
            const double mse = errorTotals[name] / static_cast<double>(voxels);
            results[name]["cv_normalized_mse"] = real(mse);
            results[name]["cv_mse"] = real(mse * (sd * sd));
        }
        auto comparisons = sequence();
        for (auto left = plans.begin(); left != plans.end(); ++left) {
            auto right = left;
            for (++right; right != plans.end(); ++right) {
                Vector delta = errorBlocks[left->first] - errorBlocks[right->first];
                for (std::uint64_t i = 0; i < blocks; ++i) delta[i] /= static_cast<double>(counts[i]);
                const double deltaMean = sum(delta) / static_cast<double>(blocks);
                const Vector squared = (delta.array() - deltaMean).square().matrix();
                const double se = std::sqrt(sum(squared) / static_cast<double>(blocks - 1)) /
                                  std::sqrt(static_cast<double>(blocks));
                YAML::Node comparison;
                comparison["left"] = text(left->first);
                comparison["right"] = text(right->first);
                comparison["cv_normalized_mse_delta"] = real(
                    (errorTotals[left->first] - errorTotals[right->first]) / static_cast<double>(voxels));
                comparison["equal_block_mean_delta"] = real(deltaMean);
                comparison["equal_block_naive_se"] = real(se);
                comparison["conditional_bic_delta"] = real(results[left->first]["conditional_bic"].as<double>() -
                                                            results[right->first]["conditional_bic"].as<double>());
                comparison["selected_geometry_bic_delta"] = real(results[left->first]["selected_geometry_bic"].as<double>() -
                                                                  results[right->first]["selected_geometry_bic"].as<double>());
                comparisons.push_back(comparison);
            }
        }
        for (const auto& [name, scene] : plans) {
            for (const char* field : {"block_rss", "conditional_bic", "selected_geometry_bic", "cv_normalized_mse", "cv_mse"})
                if (!std::isfinite(results[name][field].as<double>()))
                    return statusResult(common, "fit_failed", "Nonfinite fit result");
        }
        for (const auto& comparison : comparisons) {
            for (const char* field : {"cv_normalized_mse_delta", "equal_block_mean_delta", "equal_block_naive_se", "conditional_bic_delta", "selected_geometry_bic_delta"})
                if (!std::isfinite(comparison[field].as<double>()))
                    return statusResult(common, "fit_failed", "Nonfinite fit result");
        }
        auto result = statusResult(common, "scored");
        result["neighbor_ids"] = sequence();
        for (const auto& body : kept) result["neighbor_ids"].push_back(text(idString((*body.source)["cell_id"])));
        result["plans"] = results;
        result["comparisons"] = comparisons;
        result["training_voxels_by_fold"] = sequence();
        result["training_voxels_by_fold"].push_back(trainingRows[0]);
        result["training_voxels_by_fold"].push_back(trainingRows[1]);
        result["unique_body_bases"] = cells.size();
        return result;
    } catch (const std::bad_alloc&) {
        YAML::Node result;
        result["status"] = "resource_limit";
        result["reason"] = "Native scorer allocation failed; no partial score is returned";
        result["background"] = background;
        result["template"] = templ;
        return result;
    } catch (const YAML::Exception& error) {
        YAML::Node result;
        result["status"] = "invalid_input";
        result["reason"] = error.what();
        result["background"] = background;
        result["template"] = templ;
        return result;
    } catch (const std::invalid_argument& error) {
        YAML::Node result;
        result["status"] = "invalid_input";
        result["reason"] = error.what();
        result["background"] = background;
        result["template"] = templ;
        return result;
    } catch (const std::overflow_error& error) {
        YAML::Node result;
        result["status"] = "invalid_input";
        result["reason"] = error.what();
        result["background"] = background;
        result["template"] = templ;
        return result;
    } catch (const std::runtime_error& error) {
        YAML::Node result;
        result["status"] = "fit_failed";
        result["reason"] = error.what();
        result["background"] = background;
        result["template"] = templ;
        return result;
    }
}

}  // namespace celluniverse::scene
