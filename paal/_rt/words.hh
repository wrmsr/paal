#pragma once

#include "python.hh"


namespace rt {


extern PyType_Spec raw_words_spec;
extern PyType_Spec profile_store_spec;

void
words_after_fork_child();


}  // namespace rt
