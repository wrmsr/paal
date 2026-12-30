#pragma once

#include "python.hh"


namespace rt {


// Noted-types weakref feedback registry (docs/63).
void
noted_types_settle();

void
noted_types_after_fork_child();


}  // namespace rt
