#include "SceneAncestry.hpp"
#include "PythonJson.hpp"
#include <cmath>
#include <cstdint>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

namespace celluniverse::history {
namespace {
using Key = std::pair<std::int64_t, std::string>;
using Link = std::pair<Key, std::string>;
using assignment::number;
using assignment::text;

int integer(const YAML::Node& value) {
    const double x = number(value);
    if (!std::isfinite(x) || x < std::numeric_limits<int>::min()
        || x > std::numeric_limits<int>::max())
        throw std::invalid_argument("Ancestral frame or index is outside integer range");
    return static_cast<int>(x);
}
std::string str(const YAML::Node& value) {
    return value.IsScalar() ? value.as<std::string>() : "";
}
bool equalNumbers(const YAML::Node& left, const YAML::Node& right) {
    if (left.IsSequence() != right.IsSequence()) return false;
    if (left.IsSequence()) {
        if (left.size() != right.size()) return false;
        for (std::size_t i = 0; i < left.size(); ++i)
            if (!equalNumbers(left[i], right[i])) return false;
        return true;
    }
    return number(left) == number(right);
}
bool equalGeometry(const YAML::Node& left, const YAML::Node& right) {
    return equalNumbers(left["center_xyz"], right["center_xyz"])
        && equalNumbers(left["shape_matrix"], right["shape_matrix"]);
}
YAML::Node endpoint(const Key& key) {
    YAML::Node result;
    result["frame"] = key.first;
    result["cell_id"] = text(key.second);
    return result;
}
}

YAML::Node ancestralBasinSeparation(const YAML::Node& lineage, int frame,
    const YAML::Node& parents, const YAML::Node& indices,
    const YAML::Node& spacing, const BasinEvidence& basin) {
    YAML::Node audit;
    audit["complete"] = false;
    audit["separated"] = false;
    audit["gt_access"] = false;
    audit["ancestral_steps"] = YAML::Node(YAML::NodeType::Sequence);
    audit["frames"] = YAML::Node(YAML::NodeType::Sequence);
    audit["policy"] = "Validate every step back across adjacent continuations or complete binary divisions; only two distinct simultaneous ancestors can establish independent 3D image basins. A common ancestor is never duplicated into two historical targets.";
    audit["limitation"] = "Ancestral image independence supports a continuity prior, not a proof that every recorded division was biologically real.";

    // Borrow immutable nodes for this synchronous walk. No copied mother or
    // fabricated geometric observation is introduced into the ledger.
    std::map<std::int64_t, std::map<std::string, YAML::Node>> frames;
    for (const auto& record : lineage["frames"]) {
        const int f = integer(record["frame"]);
        if (f >= frame) continue;
        std::map<std::string, YAML::Node> cells;
        for (const auto& cell : record["cells"])
            cells.emplace(str(cell["cell_id"]), cell);
        if (frames.count(f) || cells.size() != record["cells"].size()) {
            audit["reason"] = "Duplicate historical frame or identity";
            return audit;
        }
        frames.emplace(f, std::move(cells));
    }
    const auto saved = [&](const Key& key) -> YAML::Node {
        const auto at = frames.find(key.first);
        if (at == frames.end()) return YAML::Node(YAML::NodeType::Null);
        const auto cell = at->second.find(key.second);
        return cell == at->second.end() ? YAML::Node(YAML::NodeType::Null) : cell->second;
    };
    std::vector<Key> keys;
    std::vector<std::size_t> parentIndices;
    for (const auto& item : indices) {
        std::int64_t i = integer(item);
        if (i < 0) i += static_cast<std::int64_t>(parents.size());
        if (i < 0 || static_cast<std::uint64_t>(i) >= parents.size())
            throw std::out_of_range("Ancestral parent index");
        parentIndices.push_back(static_cast<std::size_t>(i));
        keys.emplace_back(static_cast<std::int64_t>(frame) - 1,
                          str(parents[static_cast<std::size_t>(i)]["cell_id"]));
    }
    if (keys.size() != 2 || std::set<Key>(keys.begin(), keys.end()).size() != 2
        || !frames.count(static_cast<std::int64_t>(frame) - 1)) {
        audit["reason"] = "Missing two distinct preceding observations";
        return audit;
    }
    for (std::size_t i = 0; i < keys.size(); ++i) {
        const auto cell = saved(keys[i]);
        if (cell.IsNull() || !equalGeometry(cell, parents[parentIndices[i]])) {
            audit["reason"] = "History does not exactly match current parent geometry";
            return audit;
        }
    }
    std::map<Key, Link> incoming;
    std::map<Key, std::vector<Link>> outgoing;
    for (const auto& edge : lineage["edges"]) {
        const int to = integer(edge["to_frame"]);
        if (to >= frame) continue;
        const Key key{to, str(edge["to_cell_id"])};
        const Key source{integer(edge["from_frame"]), str(edge["from_cell_id"])};
        if (incoming.count(key)) {
            audit["reason"] = "Multiple historical incoming links";
            return audit;
        }
        const auto kind = str(edge["kind"]);
        incoming.emplace(key, Link{source, kind});
        outgoing[source].emplace_back(key, kind);
    }
    while (true) {
        std::vector<Key> previous;
        YAML::Node step(YAML::NodeType::Sequence);
        for (const auto& key : keys) {
            const auto edge = incoming.find(key);
            if (edge == incoming.end()) {
                audit["complete"] = true;
                audit["reason"] = "Ancestral path reaches an unreviewed initialization or missing link";
                return audit;
            }
            const auto& source = edge->second.first;
            const auto& kind = edge->second.second;
            if (source.first != key.first - 1 || saved(source).IsNull()) {
                audit["reason"] = "Nonadjacent or absent ancestor";
                return audit;
            }
            const auto& children = outgoing.at(source);
            bool valid = false;
            if (kind == "continuation") {
                valid = source.second == key.second && children.size() == 1
                    && children[0] == Link{key, "continuation"};
            } else if (kind == "division") {
                std::set<Key> unique;
                for (const auto& child : children) unique.insert(child.first);
                valid = children.size() == 2 && unique.size() == 2;
                if (valid) for (const auto& child : children) {
                    const auto& c = child.first;
                    const auto parent = incoming.find(c);
                    const auto observed = saved(c);
                    const auto parentId = observed.IsMap() ? observed["parent_id"] : YAML::Node(YAML::NodeType::Null);
                    if (child.second != "division" || c.first != key.first
                        || c.second == source.second || parent == incoming.end()
                        || parent->second != Link{source, "division"}
                        || observed.IsNull() || !parentId.IsDefined() || parentId.IsNull()
                        || assignment::canonicalJson(parentId) != assignment::canonicalJson(text(source.second))) {
                        valid = false;
                        break;
                    }
                }
            }
            if (!valid) {
                audit["reason"] = "Incomplete, conflicting or invalid ancestor event";
                return audit;
            }
            previous.push_back(source);
            YAML::Node row;
            row["child"] = endpoint(key);
            row["ancestor"] = endpoint(source);
            row["event"] = text(kind);
            row["complete_binary_division"] = kind == "division";
            step.push_back(row);
        }
        audit["ancestral_steps"].push_back(step);
        if (std::set<Key>(previous.begin(), previous.end()).size() != 2) {
            audit["complete"] = true;
            audit["reason"] = "Both paths reach the same ancestor; one body cannot establish two independent historical targets";
            return audit;
        }
        if (previous[0].first != previous[1].first) {
            audit["reason"] = "Ancestor observations do not share the same frame";
            return audit;
        }
        const auto f = previous[0].first;
        YAML::Node cells(YAML::NodeType::Sequence);
        for (const auto& key : previous) cells.push_back(saved(key));
        if (!basin) throw std::invalid_argument("Ancestral basin callback is required");
        const double saddle = basin(static_cast<int>(f), cells, spacing);
        if (!std::isfinite(saddle)) {
            audit["reason"] = "Nonfinite historical image evidence";
            return audit;
        }
        YAML::Node row;
        row["frame"] = f;
        for (const auto& key : previous) row["cell_ids"].push_back(text(key.second));
        row["saddle"] = assignment::real(saddle);
        audit["frames"].push_back(row);
        if (saddle > 0) {
            audit["complete"] = true;
            audit["separated"] = true;
            audit["reason"] = "Two distinct fully mapped ancestor lines have independent 3D image basins";
            return audit;
        }
        keys = std::move(previous);
    }
}
}
