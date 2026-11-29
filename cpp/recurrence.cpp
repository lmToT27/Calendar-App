#include "recurrence.hpp"

#include <algorithm>
#include <stdexcept>
#include <tuple>

namespace cal {
namespace {

// Howard Hinnant's public-domain civil calendar algorithms. Ordinals use the
// same epoch as datetime.date.toordinal(): 0001-01-01 == 1.
std::tuple<int, unsigned, unsigned> civil_from_ordinal(int64_t ordinal) {
    int64_t z = ordinal - 719163;
    z += 719468;
    const int64_t era = (z >= 0 ? z : z - 146096) / 146097;
    const unsigned doe = static_cast<unsigned>(z - era * 146097);
    const unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    int year = static_cast<int>(yoe) + static_cast<int>(era) * 400;
    const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const unsigned mp = (5 * doy + 2) / 153;
    const unsigned day = doy - (153 * mp + 2) / 5 + 1;
    const unsigned month = mp < 10 ? mp + 3 : mp - 9;
    year += month <= 2;
    return {year, month, day};
}

int weekday(int64_t ordinal) {
    int value = static_cast<int>((ordinal - 1) % 7);
    return value < 0 ? value + 7 : value;  // Monday == 0
}

bool contains(const std::vector<int>& values, int value) {
    return std::find(values.begin(), values.end(), value) != values.end();
}

}

std::vector<int64_t> expand_recurrence_days(
    int64_t start,
    int64_t range_start,
    int64_t range_end,
    const std::string& frequency,
    int interval,
    const std::vector<int>& by_weekdays,
    std::optional<int> count,
    std::optional<int64_t> until) {
    if (interval <= 0) throw std::invalid_argument("interval must be positive");
    if (range_end < range_start) throw std::invalid_argument("invalid range");
    for (int value : by_weekdays) {
        if (value < 0 || value > 6) throw std::invalid_argument("invalid weekday");
    }
    if (count && *count <= 0) return {};

    auto [start_year, start_month, start_day] = civil_from_ordinal(start);
    const int64_t start_week = start - weekday(start);
    const std::vector<int> weekdays = by_weekdays.empty()
        ? std::vector<int>{weekday(start)} : by_weekdays;
    std::vector<int64_t> output;
    int seen = 0;
    const int64_t last = std::min(
        range_end - 1, until.value_or(range_end - 1));

    for (int64_t day = start; day <= last; ++day) {
        bool matches = false;
        if (frequency == "DAILY") {
            matches = (day - start) % interval == 0;
        } else if (frequency == "WEEKLY") {
            const int64_t week = day - weekday(day);
            matches = ((week - start_week) / 7) % interval == 0
                && contains(weekdays, weekday(day));
        } else {
            auto [year, month, month_day] = civil_from_ordinal(day);
            if (frequency == "MONTHLY") {
                const int months = (year - start_year) * 12
                    + static_cast<int>(month) - static_cast<int>(start_month);
                matches = months >= 0 && months % interval == 0
                    && month_day == start_day;
            } else if (frequency == "YEARLY") {
                matches = (year - start_year) % interval == 0
                    && month == start_month && month_day == start_day;
            } else {
                throw std::invalid_argument("unsupported frequency");
            }
        }
        if (!matches) continue;
        ++seen;
        if (count && seen > *count) break;
        if (day >= range_start && day < range_end) output.push_back(day);
    }
    return output;
}

}
