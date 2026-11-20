#pragma once
#include <Eigen/Core>
#include <cstddef>
#include <string>

namespace celluniverse::scene {
// Direct SciPy 1.13.1 NNLS, without scene column normalization.
Eigen::VectorXd rawNonnegativeLeastSquares(const Eigen::MatrixXd&, const Eigen::VectorXd&);
struct FitResult {
    Eigen::VectorXd background;
    Eigen::VectorXd weights;
};
// Mirrors scene_evidence._fit and _fit_compressed. originalRows controls the
// pre-compression rank and norm cutoffs; zero selects the ordinary row count.
FitResult fit(const Eigen::MatrixXd& bg, const Eigen::MatrixXd& positive,
              const Eigen::VectorXd& y, std::size_t originalRows = 0);
Eigen::MatrixXd thinR(const Eigen::MatrixXd& matrix);
int matrixRank(const Eigen::MatrixXd& matrix);
Eigen::Vector3d symmetricEigenvalues(const Eigen::Matrix3d& matrix);
Eigen::MatrixXd bodyColumns(const Eigen::MatrixXd& xyz, const Eigen::Vector3d& center,
                           const Eigen::Matrix3d& shape, const std::string& templ);
}
