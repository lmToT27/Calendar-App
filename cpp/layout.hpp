#pragma once

#include <cstddef>
#include <vector>

#include "event.hpp"

namespace cal {

struct LayoutItem {
    std::size_t index = 0;
    int column = 0;
    int columns = 1;
};

std::vector<LayoutItem> layout_events(const std::vector<Event>& events);

}
