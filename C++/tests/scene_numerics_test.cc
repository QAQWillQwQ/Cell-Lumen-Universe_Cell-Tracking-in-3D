#include "SceneNumerics.hpp"
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>

using namespace celluniverse::scene;
void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}
int main() {
    try {
        Eigen::MatrixXd bg = Eigen::MatrixXd::Ones(3, 1), positive(3, 1);
        positive << 0., 1., 2.;
        Eigen::VectorXd y(3); y << 1., 3., 5.;
        auto exact = fit(bg, positive, y);
        require(std::abs(exact.background[0] - 1.) < 1e-13, "Background coefficient changed");
        require(std::abs(exact.weights[0] - 2.) < 1e-13, "Positive signal coefficient changed");
        y << 3., 2., 1.;
        auto negative = fit(bg, positive, y);
        require(negative.weights[0] == 0., "A negative signal amplitude must stay constrained to zero");
        require(std::abs(negative.background[0] - 2.) < 1e-13, "Constrained background incorrect");

        Eigen::MatrixXd cutoffBg = Eigen::MatrixXd::Zero(3, 2), cutoffPositive = Eigen::MatrixXd::Zero(3, 1);
        cutoffBg(0, 0) = 1000.; cutoffBg(1, 1) = 1e-7;
        cutoffPositive(2, 0) = std::numeric_limits<double>::epsilon() * 1000000 / 2;
        y << 0., 1., 1.;
        auto cutoff = fit(cutoffBg, cutoffPositive, y, 1000000);
        require(cutoff.background[1] == 0. && cutoff.weights[0] == 0., "Compressed fit ignored original row cutoffs");

        Eigen::MatrixXd a(3, 2); a << 1., 2., 2., 4., 3., 6.;
        require(matrixRank(a) == 1, "Duplicate proportional columns gained rank");
        auto r = thinR(a);
        require(r.rows() == 2 && r.cols() == 2, "Reduced QR shape incorrect");
        require((r.transpose() * r - a.transpose() * a).norm() < 1e-12, "QR changed the least squares objective");

        Eigen::MatrixXd xyz(3, 3); xyz << 1., 0., 0., std::nextafter(1., 2.), 0., 0., 0., 0., 0.;
        auto mask = bodyColumns(xyz, Eigen::Vector3d::Zero(), Eigen::Matrix3d::Identity(), "mask");
        require(mask(0, 0) == 1. && mask(1, 0) == 0. && mask(2, 0) == 1., "Mask boundary must include exactly r <= 1");
        bool failed = false;
        try { bodyColumns(xyz, Eigen::Vector3d::Zero(), Eigen::Matrix3d::Zero(), "smooth"); }
        catch (const std::runtime_error&) { failed = true; }
        require(failed, "Singular geometry must fail rather than generate partial columns");
        std::cout << "Native scene numerical contracts passed\n";
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n'; return 1;
    }
}
