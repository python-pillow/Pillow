/* ARM SIMD support for raw RGB rows. */
#ifndef PILLOW_RGB_SIMD_H
#define PILLOW_RGB_SIMD_H

#if defined(__aarch64__) && defined(__ARM_NEON)
#include <arm_neon.h>

#if defined(__ARM_FEATURE_SVE)
#include <arm_sve.h>
#define RGB_SVE_TARGET
#define RGB_HAS_SVE() 1
#elif defined(__linux__) && !defined(__ANDROID__) && defined(__has_include)
#if __has_include(<arm_sve.h>) && __has_include(<sys/auxv.h>) && __has_include(<asm/hwcap.h>)
#include <sys/auxv.h>
#include <asm/hwcap.h>
#if defined(HWCAP_SVE) && defined(AT_HWCAP)
#if defined(__clang__) && __clang_major__ >= 13
#define RGB_SVE_TARGET __attribute__((target("sve")))
#elif !defined(__clang__) && defined(__GNUC__) && __GNUC__ >= 10
#define RGB_SVE_TARGET __attribute__((target("arch=armv8.2-a+sve")))
#endif
#ifdef RGB_SVE_TARGET
#include <arm_sve.h>
#define RGB_HAS_SVE() (getauxval(AT_HWCAP) & HWCAP_SVE)
#endif
#endif
#endif
#endif
#endif

#endif
