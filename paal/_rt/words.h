#pragma once

#include "py.h"


// === === === //


extern PyType_Spec raw_words_spec;
extern PyType_Spec profile_store_spec;

void
words_after_fork_child(void);
