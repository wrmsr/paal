#pragma once

#include "py.h"


// === === === //


// Noted-types weakref feedback registry (docs/63).
void
noted_types_settle(void);

void
noted_types_after_fork_child(void);
