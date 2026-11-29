#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

namespace cal {

std::vector<int64_t> expand_recurrence_days(
    int64_t start_ordinal,
    int64_t range_start_ordinal,
    int64_t range_end_ordinal,
    const std::string& frequency,
    int interval,
    const std::vector<int>& by_weekdays,
    std::optional<int> count,
    std::optional<int64_t> until_ordinal);

}
