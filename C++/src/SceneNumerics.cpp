#include "SceneNumerics.hpp"

// NNLS active-set logic is adapted from SciPy 1.13.1. Its BSD license and
// source attribution are preserved in third_party_notices/NOTICE_SciPy_NNLS.txt.

#include <algorithm>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <vector>

// LP64 BLAS/LAPACK from the same OpenBLAS distribution as the verified NumPy
// reference. No interpreter, Python extension or child process is involved.
extern "C" {
void dgemm_(const char*, const char*, const int*, const int*, const int*,
            const double*, const double*, const int*, const double*, const int*,
            const double*, double*, const int*);
void dgemv_(const char*, const int*, const int*, const double*, const double*,
            const int*, const double*, const int*, const double*, double*, const int*);
void dgesdd_(const char*, const int*, const int*, double*, const int*, double*,
             double*, const int*, double*, const int*, double*, const int*, int*, int*);
void dgeqrf_(const int*, const int*, double*, const int*, double*, double*, const int*, int*);
void dgelsd_(const int*, const int*, const int*, double*, const int*, double*,
             const int*, double*, const double*, int*, double*, const int*, int*, int*);
void dsysv_(const char*, const int*, const int*, double*, const int*, int*,
            double*, const int*, double*, const int*, int*);
void dgesv_(const int*, const int*, double*, const int*, int*, double*, const int*, int*);
void dsyevd_(const char*, const char*, const int*, double*, const int*, double*,
             double*, const int*, int*, const int*, int*);
}

namespace celluniverse::scene {
namespace {
using Eigen::MatrixXd;
using Eigen::VectorXd;
constexpr double eps = std::numeric_limits<double>::epsilon();

int checkedSize(Eigen::Index value) {
    if (value < 0 || value > std::numeric_limits<int>::max())
        throw std::invalid_argument("Matrix exceeds LP64 LAPACK dimensions");
    return static_cast<int>(value);
}

void checkInfo(int info, const char* routine) {
    if (info != 0)
        throw std::runtime_error(std::string(routine) + " failed with info=" + std::to_string(info));
}

int workspace(double query) {
    if (!std::isfinite(query) || query < 1 || query > std::numeric_limits<int>::max())
        throw std::runtime_error("LAPACK workspace size exceeds supported range");
    return static_cast<int>(query);
}

MatrixXd product(const MatrixXd& a, const MatrixXd& b, bool transposeA = false,
                 bool transposeB = false) {
    int m = checkedSize(transposeA ? a.cols() : a.rows());
    int k = checkedSize(transposeA ? a.rows() : a.cols());
    int n = checkedSize(transposeB ? b.rows() : b.cols());
    if (k != (transposeB ? b.cols() : b.rows()))
        throw std::invalid_argument("Matrix product dimension mismatch");
    MatrixXd out = MatrixXd::Zero(m, n);
    if (m == 0 || n == 0 || k == 0) return out;
    char ta = transposeA ? 'T' : 'N', tb = transposeB ? 'T' : 'N';
    int lda = std::max(1, checkedSize(a.rows())), ldb = std::max(1, checkedSize(b.rows()));
    int ldc = std::max(1, m);
    double one = 1., zero = 0.;
    dgemm_(&ta, &tb, &m, &n, &k, &one, a.data(), &lda, b.data(), &ldb, &zero, out.data(), &ldc);
    return out;
}

VectorXd matvec(const MatrixXd& a, const VectorXd& x, bool transpose = false) {
    int m = checkedSize(a.rows()), n = checkedSize(a.cols());
    if (x.size() != (transpose ? m : n))
        throw std::invalid_argument("Matrix vector dimension mismatch");
    VectorXd out = VectorXd::Zero(transpose ? n : m);
    if (m == 0 || n == 0) return out;
    char op = transpose ? 'T' : 'N';
    int lda = std::max(1, m), inc = 1;
    double one = 1., zero = 0.;
    dgemv_(&op, &m, &n, &one, a.data(), &lda, x.data(), &inc, &zero, out.data(), &inc);
    return out;
}

struct Svd { MatrixXd u; VectorXd singular; };
Svd svd(const MatrixXd& input, bool vectors) {
    int m = checkedSize(input.rows()), n = checkedSize(input.cols()), k = std::min(m, n);
    if (!input.allFinite()) throw std::runtime_error("SVD requires finite input");
    if (k == 0) return {MatrixXd(m, 0), VectorXd(0)};
    MatrixXd a = input;
    VectorXd singular(k);
    MatrixXd u = vectors ? MatrixXd(m, k) : MatrixXd(1, 1);
    MatrixXd vt = vectors ? MatrixXd(k, n) : MatrixXd(1, 1);
    char job = vectors ? 'S' : 'N';
    int lda = std::max(1, m), ldu = vectors ? std::max(1, m) : 1;
    int ldvt = vectors ? std::max(1, k) : 1, lwork = -1, info = 0;
    std::vector<int> iwork(std::max(1, 8 * k));
    double query = 0.;
    dgesdd_(&job, &m, &n, a.data(), &lda, singular.data(), u.data(), &ldu,
            vt.data(), &ldvt, &query, &lwork, iwork.data(), &info);
    checkInfo(info, "dgesdd workspace");
    lwork = workspace(query);
    std::vector<double> work(lwork);
    dgesdd_(&job, &m, &n, a.data(), &lda, singular.data(), u.data(), &ldu,
            vt.data(), &ldvt, work.data(), &lwork, iwork.data(), &info);
    checkInfo(info, "dgesdd");
    return {std::move(u), std::move(singular)};
}

VectorXd leastSquares(const MatrixXd& input, const VectorXd& target, double rcond) {
    int m = checkedSize(input.rows()), n = checkedSize(input.cols()), k = std::min(m, n);
    if (target.size() != m) throw std::invalid_argument("Least squares dimension mismatch");
    if (n == 0) return VectorXd(0);
    if (m == 0) return VectorXd::Zero(n);
    MatrixXd a = input;
    int lda = std::max(1, m), ldb = std::max({1, m, n}), rhs = 1;
    VectorXd b = VectorXd::Zero(ldb); b.head(m) = target;
    VectorXd singular(k);
    // DGELSD integer workspace: 3*k*NLVL + 11*k. This conservative allocation
    // covers all positive SMLSIZ values without relying on a vendor query.
    auto levels = static_cast<std::size_t>(std::ceil(std::log2(static_cast<double>(k) + 1.))) + 1;
    std::vector<int> iwork(std::max<std::size_t>(1, (3 * levels + 11) * static_cast<std::size_t>(k)));
    int rank = 0, info = 0, lwork = -1;
    double query = 0.;
    dgelsd_(&m, &n, &rhs, a.data(), &lda, b.data(), &ldb, singular.data(), &rcond,
            &rank, &query, &lwork, iwork.data(), &info);
    checkInfo(info, "dgelsd workspace");
    lwork = workspace(query);
    std::vector<double> work(lwork);
    dgelsd_(&m, &n, &rhs, a.data(), &lda, b.data(), &ldb, singular.data(), &rcond,
            &rank, work.data(), &lwork, iwork.data(), &info);
    checkInfo(info, "dgelsd");
    return b.head(n);
}

VectorXd symmetricSolve(MatrixXd a, VectorXd b) {
    int n = checkedSize(a.rows());
    if (a.cols() != n || b.size() != n)
        throw std::invalid_argument("Symmetric solve dimension mismatch");
    if (n == 0) return b;
    char upper = 'U'; // scipy.linalg.solve(..., assume_a='sym', lower=False).
    int rhs = 1, lda = std::max(1, n), ldb = std::max(1, n), info = 0, lwork = -1;
    std::vector<int> pivots(n);
    double query = 0.;
    dsysv_(&upper, &n, &rhs, a.data(), &lda, pivots.data(), b.data(), &ldb, &query, &lwork, &info);
    checkInfo(info, "dsysv workspace");
    lwork = workspace(query);
    std::vector<double> work(lwork);
    dsysv_(&upper, &n, &rhs, a.data(), &lda, pivots.data(), b.data(), &ldb, work.data(), &lwork, &info);
    checkInfo(info, "dsysv");
    return b;
}

// The active-set steps intentionally follow scipy.optimize._nnls in verified
// SciPy 1.13.1. Outer passes are not iteration-counted; only the inner correction
// loop consumes maxiter. This is not a replacement optimization objective.
VectorXd nonnegativeLeastSquares(const MatrixXd& a, const VectorXd& b) {
    const int m = checkedSize(a.rows()), n = checkedSize(a.cols());
    if (b.size() != m || !a.allFinite() || !b.allFinite())
        throw std::invalid_argument("NNLS requires finite compatible input");
    MatrixXd ata = product(a, a, true, false);
    VectorXd atb = matvec(a, b, true);
    VectorXd x = VectorXd::Zero(n), s = VectorXd::Zero(n), w = atb;
    std::vector<bool> active(n, false);
    const double tolerance = 10. * std::max(m, n) * eps;
    const int maxiter = 10000;
    int iteration = 0;

    auto resolve = [&]() {
        std::vector<int> ids;
        for (int i = 0; i < n; ++i) if (active[i]) ids.push_back(i);
        MatrixXd aa(ids.size(), ids.size()); VectorXd bb(ids.size());
        for (std::size_t i = 0; i < ids.size(); ++i) {
            bb[i] = atb[ids[i]];
            for (std::size_t j = 0; j < ids.size(); ++j) aa(i, j) = ata(ids[i], ids[j]);
        }
        VectorXd solution = symmetricSolve(std::move(aa), std::move(bb));
        for (std::size_t i = 0; i < ids.size(); ++i) s[ids[i]] = solution[i];
    };
    for (;;) {
        bool pending = false;
        for (int i = 0; i < n; ++i) if (!active[i] && w[i] > tolerance) pending = true;
        if (!pending) break;
        // np.argmax(w * (~P)) keeps the first maximum, including zeroed P.
        int k = 0; double largest = active[0] ? 0. : w[0];
        for (int i = 1; i < n; ++i) {
            const double candidate = active[i] ? 0. : w[i];
            if (candidate > largest) { largest = candidate; k = i; }
        }
        active[k] = true;
        s.setZero(); resolve();
        for (;;) {
            bool negative = false;
            for (int i = 0; i < n; ++i) if (active[i] && s[i] < 0.) negative = true;
            if (iteration >= maxiter || !negative) break;
            ++iteration;
            double alpha = std::numeric_limits<double>::infinity();
            for (int i = 0; i < n; ++i) if (active[i] && s[i] < 0.)
                alpha = std::min(alpha, x[i] / (x[i] - s[i]));
            for (int i = 0; i < n; ++i) x[i] *= 1. - alpha;
            for (int i = 0; i < n; ++i) x[i] += alpha * s[i];
            for (int i = 0; i < n; ++i) if (x[i] <= tolerance) active[i] = false;
            resolve();
            for (int i = 0; i < n; ++i) if (!active[i]) s[i] = 0.;
        }
        x = s; w = atb - matvec(ata, x);
        if (iteration == maxiter) throw std::runtime_error("Maximum number of iterations reached.");
    }
    return x;
}
}

VectorXd rawNonnegativeLeastSquares(const MatrixXd& a, const VectorXd& b) { return nonnegativeLeastSquares(a, b); }

MatrixXd thinR(const MatrixXd& matrix) {
    int m = checkedSize(matrix.rows()), n = checkedSize(matrix.cols()), k = std::min(m, n);
    if (!matrix.allFinite()) throw std::runtime_error("QR requires finite input");
    if (k == 0) return MatrixXd(0, n);
    MatrixXd a = matrix; VectorXd tau(k);
    int lda = std::max(1, m), lwork = -1, info = 0; double query = 0.;
    dgeqrf_(&m, &n, a.data(), &lda, tau.data(), &query, &lwork, &info);
    checkInfo(info, "dgeqrf workspace");
    lwork = workspace(query); std::vector<double> work(lwork);
    dgeqrf_(&m, &n, a.data(), &lda, tau.data(), work.data(), &lwork, &info);
    checkInfo(info, "dgeqrf");
    MatrixXd result = MatrixXd::Zero(k, n);
    result.triangularView<Eigen::Upper>() = a.topRows(k).triangularView<Eigen::Upper>();
    return result;
}

int matrixRank(const MatrixXd& matrix) {
    auto decomp = svd(matrix, false);
    if (decomp.singular.size() == 0) return 0;
    double threshold = decomp.singular[0] * std::max(matrix.rows(), matrix.cols()) * eps;
    return static_cast<int>((decomp.singular.array() > threshold).count());
}

Eigen::Vector3d symmetricEigenvalues(const Eigen::Matrix3d& matrix) {
    if (!matrix.allFinite()) throw std::invalid_argument("Eigenvalues require finite matrix");
    Eigen::Matrix3d a = matrix;
    Eigen::Vector3d values;
    char job = 'N', lower = 'L';
    int n = 3, lda = 3, lwork = -1, liwork = -1, info = 0, iquery = 0;
    double query = 0.;
    dsyevd_(&job, &lower, &n, a.data(), &lda, values.data(), &query, &lwork, &iquery, &liwork, &info);
    checkInfo(info, "dsyevd workspace");
    lwork = workspace(query); liwork = std::max(1, iquery);
    std::vector<double> work(lwork); std::vector<int> iwork(liwork);
    dsyevd_(&job, &lower, &n, a.data(), &lda, values.data(), work.data(), &lwork, iwork.data(), &liwork, &info);
    checkInfo(info, "dsyevd");
    return values;
}

FitResult fit(const MatrixXd& bg, const MatrixXd& positive, const VectorXd& y,
              std::size_t originalRows) {
    if (bg.rows() != y.size() || positive.rows() != y.size() || bg.cols() == 0 || bg.rows() == 0)
        throw std::invalid_argument("Fit requires compatible nonempty background and target");
    if (!bg.allFinite() || !positive.allFinite() || !y.allFinite())
        throw std::invalid_argument("Fit requires finite inputs");
    const std::size_t rows = originalRows == 0 ? static_cast<std::size_t>(bg.rows()) : originalRows;
    auto decomp = svd(bg, true);
    const double threshold = eps * std::max(rows, static_cast<std::size_t>(bg.cols())) * decomp.singular[0];
    const int rank = static_cast<int>((decomp.singular.array() > threshold).count());
    MatrixXd q = decomp.u.leftCols(rank);
    VectorXd ry = y - matvec(q, matvec(q, y, true));
    VectorXd weights = VectorXd::Zero(positive.cols());
    if (positive.cols() != 0) {
        MatrixXd rx = positive - product(q, product(q, positive, true, false));
        VectorXd norms(positive.cols()); std::vector<Eigen::Index> valid;
        for (Eigen::Index j = 0; j < rx.cols(); ++j) {
            // NumPy's axis=0 norm reduces squared samples in row order.
            double squares = 0.;
            for (Eigen::Index i = 0; i < rx.rows(); ++i) squares += rx(i, j) * rx(i, j);
            norms[j] = std::sqrt(squares);
            if (norms[j] > eps * std::max<std::size_t>(rows, 1)) valid.push_back(j);
        }
        if (!valid.empty()) {
            MatrixXd normalized(rx.rows(), valid.size());
            for (std::size_t j = 0; j < valid.size(); ++j) normalized.col(j) = rx.col(valid[j]) / norms[valid[j]];
            VectorXd solution = nonnegativeLeastSquares(normalized, ry);
            for (std::size_t j = 0; j < valid.size(); ++j) weights[valid[j]] = solution[j] / norms[valid[j]];
        }
    }
    VectorXd off = leastSquares(bg, y - matvec(positive, weights),
                                eps * std::max(rows, static_cast<std::size_t>(bg.cols())));
    return {std::move(off), std::move(weights)};
}

MatrixXd bodyColumns(const MatrixXd& xyz, const Eigen::Vector3d& center,
                     const Eigen::Matrix3d& shape, const std::string& templ) {
    if (xyz.cols() != 3 || !xyz.allFinite() || !center.allFinite() || !shape.allFinite())
        throw std::invalid_argument("Body columns require finite XYZ geometry");
    if (templ != "mask" && templ != "smooth")
        throw std::invalid_argument("Unsupported body template");
    MatrixXd result(xyz.rows(), templ == "mask" ? 1 : 2);
    if (xyz.rows() == 0) return result;
    MatrixXd delta = xyz.rowwise() - center.transpose();
    MatrixXd rhs = delta.transpose(); Eigen::Matrix3d a = shape;
    int n = 3, nrhs = checkedSize(xyz.rows()), lda = 3, ldb = 3, info = 0;
    int pivots[3];
    dgesv_(&n, &nrhs, a.data(), &lda, pivots, rhs.data(), &ldb, &info);
    checkInfo(info, "dgesv");
    for (Eigen::Index i = 0; i < xyz.rows(); ++i) {
        const double r = delta(i, 0) * rhs(0, i) + delta(i, 1) * rhs(1, i) + delta(i, 2) * rhs(2, i);
        if (templ == "mask") result(i, 0) = r <= 1. ? 1. : 0.;
        else {
            result(i, 0) = std::max(1. - r, 0.);
            result(i, 1) = std::exp(-2. * r) * (r <= 4. ? 1. : 0.);
        }
    }
    return result;
}
}
