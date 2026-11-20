#include "SpatialAssignment.hpp"
#include "Highs.h"
#include "lp_data/HighsModelUtils.h"
#include "lp_data/HighsStatus.h"
#include <cmath>
#include <limits>
#include <stdexcept>
#include <type_traits>

namespace celluniverse::assignment {
namespace {
// Mirrors SciPy 1.13.1 _highs_to_scipy_status_message. Keep exact messages
// because infeasible alternatives are audited by the downstream pipeline.
SolverOutcome outcome(HighsModelStatus status, const std::string& message) {
    SolverOutcome result;
    result.objective = result.gap = std::numeric_limits<double>::quiet_NaN();
    std::string prefix;
    switch (status) {
    case HighsModelStatus::kOptimal:
        result.status = 0; prefix = "Optimization terminated successfully. "; break;
    case HighsModelStatus::kTimeLimit:
        result.status = 1; prefix = "Time limit reached. "; break;
    case HighsModelStatus::kIterationLimit:
        result.status = 1; prefix = "Iteration limit reached. "; break;
    case HighsModelStatus::kInfeasible:
        result.status = 2; prefix = "The problem is infeasible. "; break;
    case HighsModelStatus::kModelError:
        result.status = 2; break;
    case HighsModelStatus::kUnbounded:
        result.status = 3; prefix = "The problem is unbounded. "; break;
    case HighsModelStatus::kUnboundedOrInfeasible:
        result.status = 4; prefix = "The problem is unbounded or infeasible. "; break;
    case HighsModelStatus::kNotset:
    case HighsModelStatus::kLoadError:
    case HighsModelStatus::kPresolveError:
    case HighsModelStatus::kSolveError:
    case HighsModelStatus::kPostsolveError:
    case HighsModelStatus::kModelEmpty:
    case HighsModelStatus::kObjectiveBound:
    case HighsModelStatus::kObjectiveTarget:
        result.status = 4; break;
    default:
        result.status = 4; prefix = "The HiGHS status code was not recognized. "; break;
    }
    result.success = result.status == 0;
    result.message = prefix + "(HiGHS Status " + std::to_string(static_cast<int>(status))
                     + ": " + message + ")";
    return result;
}
void validate(const SparseProblem& p, double seconds) {
    if (p.rows < 0 || p.columns < 0 || !std::isfinite(seconds) || seconds < 0)
        throw std::invalid_argument("Invalid HiGHS dimensions or time limit");
    const auto n = static_cast<std::size_t>(p.columns);
    const auto m = static_cast<std::size_t>(p.rows);
    if (p.costs.size() != n || p.columnLower.size() != n || p.columnUpper.size() != n
        || p.lower.size() != m || p.upper.size() != m || p.indptr.size() != n + 1
        || p.indices.size() != p.data.size() || p.indptr.front() != 0
        || static_cast<std::size_t>(p.indptr.back()) != p.data.size())
        throw std::invalid_argument("Invalid HiGHS CSC array lengths");
    for (std::size_t i = 1; i < p.indptr.size(); ++i)
        if (p.indptr[i] < p.indptr[i-1])
            throw std::invalid_argument("Invalid HiGHS CSC offsets");
    for (int row : p.indices)
        if (row < 0 || row >= p.rows)
            throw std::invalid_argument("Invalid HiGHS CSC row index");
    for (double value : p.costs)
        if (!std::isfinite(value))
            throw std::invalid_argument("Nonfinite HiGHS objective");
    for (double value : p.data)
        if (!std::isfinite(value))
            throw std::invalid_argument("Nonfinite HiGHS matrix coefficient");
    for (const auto* bounds : {&p.lower, &p.upper, &p.columnLower, &p.columnUpper})
        for (double value : *bounds)
            if (std::isnan(value))
                throw std::invalid_argument("NaN HiGHS bound");
}
}
SolverOutcome nativeHighs(const SparseProblem& p, double seconds) {
    static_assert(sizeof(HighsInt) == sizeof(int) && std::is_same<HighsInt,int>::value,
                  "SciPy 1.13.1 wrapper uses 32 bit C int indices");
    validate(p, seconds);
    HighsLp lp;
    lp.num_col_ = p.columns;
    lp.num_row_ = p.rows;
    lp.a_matrix_.num_col_ = p.columns;
    lp.a_matrix_.num_row_ = p.rows;
    lp.a_matrix_.format_ = MatrixFormat::kColwise;
    lp.col_cost_ = p.costs;
    lp.col_lower_ = p.columnLower;
    lp.col_upper_ = p.columnUpper;
    lp.row_lower_ = p.lower;
    lp.row_upper_ = p.upper;
    lp.a_matrix_.start_ = p.indptr;
    lp.a_matrix_.index_ = p.indices;
    lp.a_matrix_.value_ = p.data;
    lp.integrality_.assign(static_cast<std::size_t>(p.columns), HighsVarType::kInteger);

    // New solver for every retry, as scipy.optimize.milp does. No presolve,
    // solver, seed, parallel, or thread override: preserve vendored defaults.
    Highs highs;
    if (highs.setOptionValue("log_to_console", false) != HighsStatus::kOk
        || highs.setOptionValue("time_limit", seconds) != HighsStatus::kOk
        || highs.setOptionValue("mip_rel_gap", 0.0) != HighsStatus::kOk)
        throw std::runtime_error("HiGHS rejected an assignment solver option");
    const auto init = highs.passModel(lp);
    if (init != HighsStatus::kOk && init != HighsStatus::kWarning)
        return outcome(HighsModelStatus::kModelError,
                       highs.modelStatusToString(HighsModelStatus::kModelError));
    const auto run = highs.run();
    const auto status = highs.getModelStatus();
    if (run == HighsStatus::kError)
        return outcome(status, highsStatusToString(run));
    const auto& info = highs.getInfo();
    const bool mip = highs.getLp().isMip();
    const bool limit = status == HighsModelStatus::kTimeLimit
                       || status == HighsModelStatus::kIterationLimit;
    const bool mipFailed = (status != HighsModelStatus::kOptimal && !limit)
                           || (limit && info.objective_function_value == kHighsInf);
    if ((mip && mipFailed) || (!mip && status != HighsModelStatus::kOptimal)) {
        return outcome(status, "model_status is " + highs.modelStatusToString(status)
                       + "; primal_status is " + utilBasisStatusToString(
                           static_cast<HighsBasisStatus>(info.primal_solution_status)));
    }
    auto result = outcome(status, highs.modelStatusToString(status));
    result.values = highs.getSolution().col_value;
    result.hasValues = true;
    result.objective = info.objective_function_value;
    // SciPy only supplies mip_gap for actual MIP, including feasible timed-out
    // incumbents. Caller still rejects any non-optimal result.
    if (mip) result.gap = info.mip_gap;
    return result;
}
}

