#include "layout.hpp"

#include <algorithm>
#include <cstdint>
#include <numeric>
#include <utility>
#include <vector>

namespace cal {

std::vector<LayoutItem> layout_events(const std::vector<Event>& events) {
    std::vector<std::size_t> order(events.size());
    std::iota(order.begin(), order.end(), 0);
    std::stable_sort(order.begin(), order.end(), [&](std::size_t a, std::size_t b) {
        if (events[a].start_ts != events[b].start_ts) {
            return events[a].start_ts < events[b].start_ts;
        }
        if (events[a].end_ts != events[b].end_ts) {
            return events[a].end_ts < events[b].end_ts;
        }
        return a < b;
    });

    std::vector<LayoutItem> result(events.size());
    std::vector<std::pair<int64_t, int>> active;  // effective end, column
    std::vector<std::size_t> cluster;
    int cluster_columns = 1;

    auto finish_cluster = [&]() {
        for (auto index : cluster) result[index].columns = cluster_columns;
        cluster.clear();
        cluster_columns = 1;
    };

    for (auto index : order) {
        const auto& event = events[index];
        active.erase(
            std::remove_if(active.begin(), active.end(), [&](const auto& item) {
                return item.first <= event.start_ts;
            }),
            active.end());
        if (active.empty() && !cluster.empty()) finish_cluster();

        int column = 0;
        for (;; ++column) {
            const bool occupied = std::any_of(
                active.begin(), active.end(),
                [&](const auto& item) { return item.second == column; });
            if (!occupied) break;
        }
        const int64_t effective_end = std::max(event.end_ts, event.start_ts + 1);
        active.emplace_back(effective_end, column);
        result[index] = LayoutItem{index, column, 1};
        cluster.push_back(index);
        cluster_columns = std::max(cluster_columns, static_cast<int>(active.size()));
    }
    if (!cluster.empty()) finish_cluster();
    return result;
}

}
