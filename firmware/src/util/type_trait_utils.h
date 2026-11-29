#ifndef OWIF_UTIL_TYPE_TRAIT_UTILS_H
#define OWIF_UTIL_TYPE_TRAIT_UTILS_H

#include <type_traits>

// ---- Common type-trait utilities ----

template <typename Enum>
constexpr std::underlying_type_t<Enum> ToUnderlying(Enum e) noexcept {
  static_assert(std::is_enum<Enum>::value, "Template parameter must be an enum type.");
  return static_cast<std::underlying_type_t<Enum>>(e);
}

#endif  // OWIF_UTIL_TYPE_TRAIT_UTILS_H
