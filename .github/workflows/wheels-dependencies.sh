#!/bin/bash

set -e

if [ -n "$CIBUILDWHEEL_BUILD_IDENTIFIER" ]; then
    # CIBUILDWHEEL_BUILD_IDENTIFIER has the format {python_version}-{os}_{arch}
    CIBW_OS_ARCH=${CIBUILDWHEEL_BUILD_IDENTIFIER#*-}
elif [ $(uname -s) = "Linux" ]; then
    # CIFuzz and docker-images run this script outside of cibuildwheel.
    CIBW_OS_ARCH="manylinux_$(uname -m)"
else
    echo "Unable to determine operating system and architecture"
    exit 1
fi

CIBW_OS=${CIBW_OS_ARCH%%_*}
CIBW_ARCH=${CIBW_OS_ARCH#*_}

# Setup that needs to be done before multibuild utils are invoked. Process
# potential cross-build platforms before native platforms to ensure that we pick
# up the cross environment.
PROJECTDIR=$(pwd)
PATCH_DIR=$(pwd)/patches

# Use a subdirectory to allow building for multiple platforms on the same machine, but
# create a "current" symlink to simplify setting PKG_CONFIG_PATH in setup.py, and
# AUDITWHEEL_LD_LIBRARY_PATH in pyproject.toml.
deps_dir=$(pwd)/build/deps
mkdir -p $deps_dir
WORKDIR=$deps_dir/$CIBW_OS_ARCH
ln -sfn $CIBW_OS_ARCH $deps_dir/current

if [ "$CIBW_OS" = "android" ]; then
    IS_ANDROID=1
    IS_MOBILE=1
    case "$CIBW_ARCH" in
        arm64_v8a) PLAT=aarch64 ;;
        x86_64) PLAT=x86_64 ;;
        *)
            echo "Unknown Android architecture '$CIBW_ARCH'"
            exit 1
    esac
    HOST_CONFIGURE_FLAGS="--host=$PLAT-linux-android"
    BUILD_PREFIX=$WORKDIR/prefix

    # When building for Android, cibuildwheel sets the CMAKE_TOOLCHAIN_FILE environment
    # variable, which includes most of the flags we need. Some additional flags are
    # required by libavif.
    android_toolchain_root=$(cd "$(dirname "$CC")/.." && pwd)
    android_ndk=$(cd "$android_toolchain_root/../../../.." && pwd)
    HOST_CMAKE_FLAGS+=" -DANDROID_TOOLCHAIN_ROOT=$android_toolchain_root"
    HOST_CMAKE_FLAGS+=" -DANDROID_NDK=$android_ndk"

elif [ "$CIBW_OS" = "ios" ]; then
    IS_IOS=1
    IS_MOBILE=1
    # IS_MACOS will be set by common_utils.sh.
    # On iOS, CIBW_ARCH is actually a multi-arch - arm64_iphoneos,
    # arm64_iphonesimulator or x86_64_iphonesimulator. Split into the CPU
    # platform, and the iOS SDK.
    PLAT=$(echo $CIBW_ARCH | sed "s/\(.*\)_\(.*\)/\1/")
    IOS_SDK=$(echo $CIBW_ARCH | sed "s/\(.*\)_\(.*\)/\2/")
    BUILD_PREFIX=$WORKDIR/prefix

    # GNU tooling insists on using aarch64 rather than arm64
    if [[ $PLAT == "arm64" ]]; then
        GNU_ARCH=aarch64
    else
        GNU_ARCH=x86_64
    fi

    IOS_SDK_PATH=$(xcrun --sdk $IOS_SDK --show-sdk-path)
    CMAKE_SYSTEM_NAME=iOS
    IOS_HOST_TRIPLE=$PLAT-apple-ios$IPHONEOS_DEPLOYMENT_TARGET
    if [[ "$IOS_SDK" == "iphonesimulator" ]]; then
        IOS_HOST_TRIPLE=$IOS_HOST_TRIPLE-simulator
    fi

    # GNU Autotools doesn't recognize the existence of arm64-apple-ios-simulator
    # as a valid host. However, the only difference between arm64-apple-ios and
    # arm64-apple-ios-simulator is the choice of sysroot, and that is
    # coordinated by CC, CFLAGS etc. From the perspective of configure, the two
    # platforms are identical, so we can use arm64-apple-ios consistently.
    # This (mostly) avoids us needing to patch config.sub in dependency sources.
    HOST_CONFIGURE_FLAGS="--disable-shared --enable-static --host=$GNU_ARCH-apple-ios --build=$GNU_ARCH-apple-darwin"

    # CMake has native support for iOS. However, most of that support is based
    # on using the Xcode builder, which isn't very helpful for most of Pillow's
    # dependencies. Therefore, we lean on the OSX configurations, plus CC, CFLAGS
    # etc. to ensure the right sysroot is selected.
    HOST_CMAKE_FLAGS="-DCMAKE_SYSTEM_NAME=$CMAKE_SYSTEM_NAME -DCMAKE_SYSTEM_PROCESSOR=$GNU_ARCH -DCMAKE_OSX_DEPLOYMENT_TARGET=$IPHONEOS_DEPLOYMENT_TARGET -DCMAKE_OSX_SYSROOT=$IOS_SDK_PATH -DBUILD_SHARED_LIBS=NO -DENABLE_SHARED=NO"

    # Meson needs to be pointed at a cross-platform configuration file
    # This will be generated once CC etc. have been evaluated.
    HOST_MESON_FLAGS="--cross-file $WORKDIR/meson-cross.txt -Dprefer_static=true -Ddefault_library=static"

elif [ "$CIBW_OS" = "macosx" ]; then
    # IS_MACOS will be set by common_utils.sh.
    PLAT=$CIBW_ARCH
    BUILD_PREFIX=$WORKDIR/prefix

elif [[ "$CIBW_OS" = *linux ]]; then
    # Build prefix will default to /usr/local
    IS_LINUX=1
    PLAT=$CIBW_ARCH
    MB_ML_LIBC=${AUDITWHEEL_POLICY::9}
    MB_ML_VER=${AUDITWHEEL_POLICY:9}

else
    echo "Unknown operating system '$CIBW_OS'"
    exit 1
fi

# Define custom utilities
source wheels/multibuild/common_utils.sh

# Android builds can be done on Linux or macOS, but we don't want to enable any behavior
# specific to those platforms.
if [ -n "$IS_ANDROID" ]; then
    unset IS_MACOS IS_OSX MB_ML_VER
fi

source wheels/multibuild/library_builders.sh
if [ -n "$IS_LINUX" ]; then
    source wheels/multibuild/manylinux_utils.sh
fi
if [ -n "$IS_MOBILE" ]; then
    # LIBRARY_PATH may cause pkg-config to omit -L options, which isn't correct when
    # cross-compiling.
    unset LIBRARY_PATH
fi

ARCHIVE_SDIR=pillow-depends-main

VERSIONS_FILE="$PROJECTDIR/.github/dependencies.json"
_get_ver() { python3 -c "import json; print(json.load(open('$VERSIONS_FILE'))['$1'])"; }
FREETYPE_VERSION=$(_get_ver freetype | tr - .)
HARFBUZZ_VERSION=$(_get_ver harfbuzz)
LIBPNG_VERSION=$(_get_ver libpng)
JPEGTURBO_VERSION=$(_get_ver jpegturbo)
OPENJPEG_VERSION=$(_get_ver openjpeg)
XZ_VERSION=$(_get_ver xz)
ZSTD_VERSION=$(_get_ver zstd)
TIFF_VERSION=$(_get_ver tiff)
LCMS2_VERSION=$(_get_ver lcms2)
ZLIB_NG_VERSION=$(_get_ver zlib-ng)
LIBWEBP_VERSION=$(_get_ver libwebp)
BZIP2_VERSION=$(_get_ver bzip2)
LIBXCB_VERSION=$(_get_ver libxcb)
BROTLI_VERSION=$(_get_ver brotli)
LIBAVIF_VERSION=$(_get_ver libavif)

function build_zlib_ng {
    if [ -e zlib-stamp ]; then return; fi
    # zlib-ng uses a "configure" script, but it's not a GNU autotools script, so
    # it doesn't honor the usual flags. Temporarily disable any
    # cross-compilation flags.
    ORIGINAL_HOST_CONFIGURE_FLAGS=$HOST_CONFIGURE_FLAGS
    unset HOST_CONFIGURE_FLAGS
    if [ -n "$IS_ANDROID" ]; then
        HOST_CONFIGURE_FLAGS="--uname=Linux"
    fi

    if [[ -n "$IS_MACOS" ]]; then
        build_github zlib-ng/zlib-ng $ZLIB_NG_VERSION --installnamedir=$BUILD_PREFIX/lib --zlib-compat
    else
        # auditwheel does not bundle libz.so.1, so link zlib-ng statically,
        # with hidden symbols so a system zlib cannot take its place.
        CFLAGS="$CFLAGS -fPIC -fvisibility=hidden" build_github zlib-ng/zlib-ng $ZLIB_NG_VERSION --static --zlib-compat
        # The shared install used to run ldconfig, which later steps rely on
        # to find libraries in /usr/local/lib. musl has no cache.
        if [[ -n "$IS_LINUX" ]] && [[ -z "$IS_ALPINE" ]]; then
            ldconfig
        fi
    fi

    HOST_CONFIGURE_FLAGS=$ORIGINAL_HOST_CONFIGURE_FLAGS
    touch zlib-stamp
}

function build_brotli {
    if [ -e brotli-stamp ]; then return; fi
    local out_dir=$(fetch_unpack https://github.com/google/brotli/archive/v$BROTLI_VERSION.tar.gz brotli-$BROTLI_VERSION.tar.gz)
    (cd $out_dir \
        && cmake -DCMAKE_INSTALL_PREFIX=$BUILD_PREFIX -DCMAKE_INSTALL_LIBDIR=$BUILD_PREFIX/lib -DCMAKE_INSTALL_NAME_DIR=$BUILD_PREFIX/lib -DCMAKE_MACOSX_BUNDLE=OFF $HOST_CMAKE_FLAGS . \
        && make -j4 install)
    touch brotli-stamp
}

function build_harfbuzz {
    if [ -e harfbuzz-stamp ]; then return; fi

    local out_dir=$(fetch_unpack https://github.com/harfbuzz/harfbuzz/releases/download/$HARFBUZZ_VERSION/harfbuzz-$HARFBUZZ_VERSION.tar.xz harfbuzz-$HARFBUZZ_VERSION.tar.xz)
    (cd $out_dir \
        && meson setup build --prefix=$BUILD_PREFIX --libdir=$BUILD_PREFIX/lib --buildtype=minsize -Dfreetype=enabled -Dglib=disabled -Dtests=disabled $HOST_MESON_FLAGS)
    (cd $out_dir/build \
        && meson install)
    touch harfbuzz-stamp
}

function build_libavif {
    if [ -e libavif-stamp ]; then return; fi

    # nasm has to be compiled for the build machine, but Android and iOS will have
    # environment variables set for cross-compilation.
    if ([[ "$PLAT" == "x86_64" ]] && [[ -z "$IS_MOBILE" ]]) || [ -n "$SANITIZER" ]; then
        build_simple nasm 3.02 https://www.nasm.us/pub/nasm/releasebuilds/3.02
        local have_nasm=1
    fi

    local build_shared=ON
    local lto=ON

    local libavif_cmake_flags

    if [[ -n "$IS_MACOS" ]]; then
        lto=OFF
        libavif_cmake_flags=(
            -DCMAKE_C_FLAGS_MINSIZEREL="-Oz -DNDEBUG -flto" \
            -DCMAKE_CXX_FLAGS_MINSIZEREL="-Oz -DNDEBUG -flto" \
            -DCMAKE_SHARED_LINKER_FLAGS_INIT="-Wl,-S,-x,-dead_strip_dylibs" \
        )
        if [[ -n "$IS_IOS" ]]; then
            build_shared=OFF
        fi
    else
        if [ -n "$IS_ANDROID" ]; then
            # CMake's internal Clang.cmake passes -fuse-ld=gold when building with LTO
            # on Android, but current versions of the NDK no longer include gold. It
            # looks like it should be possible to prevent this by setting
            # CMAKE_ANDROID_NDK_VERSION to a high enough number, but doing that using -D
            # has no effect, so maybe cibuildwheel should put it in the toolchain file.
            lto=OFF
        fi
        libavif_cmake_flags=(-DCMAKE_SHARED_LINKER_FLAGS_INIT="-Wl,--strip-all,-z,relro,-z,now")
    fi

    # AOM and dav1d both require nasm by default on x86_64. AOM has a CMake option to
    # disable it, but dav1d doesn't.
    if [[ -z "$have_nasm" ]] && [[ "$PLAT" == "x86_64" ]]; then
        # Use AOM for both encoding and decoding, and don't enable dav1d.
        libavif_cmake_flags+=(-DAOM_TARGET_CPU=generic)
    else
        # Use AOM for encoding, and dav1d for decoding.
        libavif_cmake_flags+=(
            -DAVIF_CODEC_AOM_DECODE=OFF \
            -DAVIF_CODEC_DAV1D=LOCAL
        )
    fi

    local out_dir=$(fetch_unpack https://github.com/AOMediaCodec/libavif/archive/refs/tags/v$LIBAVIF_VERSION.tar.gz libavif-$LIBAVIF_VERSION.tar.gz)

    # CONFIG_AV1_HIGHBITDEPTH=0 is a flag for libaom (included as a subproject
    # of libavif) that disables support for encoding high bit depth images.
    (cd $out_dir \
        && cmake \
            -DCMAKE_INSTALL_PREFIX=$BUILD_PREFIX \
            -DCMAKE_INSTALL_LIBDIR=$BUILD_PREFIX/lib \
            -DCMAKE_INSTALL_NAME_DIR=$BUILD_PREFIX/lib \
            -DBUILD_SHARED_LIBS=$build_shared \
            -DAVIF_LIBSHARPYUV=LOCAL \
            -DAVIF_LIBYUV=LOCAL \
            -DAVIF_CODEC_AOM=LOCAL \
            -DCONFIG_AV1_HIGHBITDEPTH=0 \
            -DCMAKE_INTERPROCEDURAL_OPTIMIZATION=$lto \
            -DCMAKE_C_VISIBILITY_PRESET=hidden \
            -DCMAKE_CXX_VISIBILITY_PRESET=hidden \
            -DCMAKE_BUILD_TYPE=MinSizeRel \
            "${libavif_cmake_flags[@]}" \
            $HOST_CMAKE_FLAGS . )

    if [[ -n "$IS_IOS" ]]; then
        # libavif's CMake configuration generates a meson cross file... but it
        # doesn't work for iOS cross-compilation. Copy in Pillow-generated
        # meson-cross config to replace the cmake-generated version.
        cp $WORKDIR/meson-cross.txt $out_dir/crossfile-apple.meson
    fi

    (cd $out_dir && make -j4 install)

    touch libavif-stamp
}

function build_zstd {
    if [ -e zstd-stamp ]; then return; fi
    local out_dir=$(fetch_unpack https://github.com/meta/zstd/releases/download/v$ZSTD_VERSION/zstd-$ZSTD_VERSION.tar.gz)
    local zstd_args="PREFIX=$BUILD_PREFIX"
    if [ -n "$IS_ANDROID" ]; then
        zstd_args+=" UNAME_TARGET_SYSTEM=Linux"
    fi
    (cd $out_dir \
        && make -j4 install $zstd_args)
    touch zstd-stamp
}

function build {
    build_xz
    if [ -n "$IS_LINUX" ] && [ -z "$IS_ALPINE" ] && [ -z "$SANITIZER" ]; then
        yum remove -y zlib-devel
    fi
    if [[ -n "$IS_MACOS" ]]; then
        CFLAGS="$CFLAGS -headerpad_max_install_names" build_zlib_ng
    else
        build_zlib_ng
    fi

    # There's no X server on mobile devices.
    if [ -z "$IS_MOBILE" ]; then
        build_simple xcb-proto 1.17.0 https://xorg.freedesktop.org/archive/individual/proto
        if [[ -n "$IS_MACOS" ]]; then
            build_simple xorgproto 2025.1 https://www.x.org/pub/individual/proto
            build_simple libXau 1.0.12 https://www.x.org/pub/individual/lib
            build_simple libpthread-stubs 0.5 https://xcb.freedesktop.org/dist
        else
            sed "s/\${pc_sysrootdir\}//" $BUILD_PREFIX/share/pkgconfig/xcb-proto.pc > $BUILD_PREFIX/lib/pkgconfig/xcb-proto.pc
        fi
        build_simple libxcb $LIBXCB_VERSION https://www.x.org/releases/individual/lib
    fi

    # -DCMAKE_POSITION_INDEPENDENT_CODE=1 is a workaround from https://github.com/libjpeg-turbo/libjpeg-turbo/issues/898
    HOST_CMAKE_FLAGS="-DCMAKE_POSITION_INDEPENDENT_CODE=1 $HOST_CMAKE_FLAGS" build_libjpeg_turbo

    if [[ -n "$IS_MACOS" ]] || [[ -n "$IS_MOBILE" ]]; then
        # Custom tiff build to include jpeg; by default, configure won't include
        # headers/libs in the BUILD_PREFIX. Explicitly disable webp,
        # libdeflate and zstd, because on x86_64 macs, it will pick up the
        # Homebrew versions of those libraries from /usr/local.
        tiff_configure_args=(
            --disable-contrib
            --disable-cxx
            --disable-dependency-tracking
            --disable-docs
            --disable-libdeflate
            --disable-tests
            --disable-tools
            --disable-webp
            --disable-zstd
            --with-jpeg-include-dir=$BUILD_PREFIX/include
            --with-jpeg-lib-dir=$BUILD_PREFIX/lib
        )
        if [[ -z "$IS_IOS" ]]; then
            # iOS links libtiff statically, but otherwise we need the dylib.
            tiff_configure_args+=(--disable-static)
        fi
        build_simple tiff $TIFF_VERSION https://download.osgeo.org/libtiff tar.gz \
            "${tiff_configure_args[@]}"
    else
        build_zstd
        build_tiff
    fi

    build_libavif
    build_libpng
    build_lcms2
    build_openjpeg

    webp_cflags="-O3 -DNDEBUG"
    if [[ -n "$IS_MACOS" ]]; then
        webp_cflags="$webp_cflags -Wl,-headerpad_max_install_names"
    fi
    webp_ldflags=""
    if [[ -n "$IS_IOS" ]]; then
        webp_ldflags="$webp_ldflags -llzma -lz"
    fi
    CFLAGS="$CFLAGS $webp_cflags" LDFLAGS="$LDFLAGS $webp_ldflags" build_simple libwebp $LIBWEBP_VERSION \
        https://storage.googleapis.com/downloads.webmproject.org/releases/webp tar.gz \
        --enable-libwebpmux --enable-libwebpdemux

    build_brotli

    if [ -n "$IS_ANDROID" ]; then
        # Our current version of bzip2 requires a patch to cross-compile, and then
        # FreeType can't find it anyway because it doesn't provide a .pc file. But
        # FreeType only uses it to load X11 bitmap fonts, which is very unlikely to be
        # useful on Android, so just skip it.
        touch bzip2-stamp
    fi

    # FreeType and HarfBuzz each want the other:
    # HarfBuzz reads font data through FreeType, and FreeType's auto-hinter asks HarfBuzz which glyphs a script covers.
    # Break the cycle by building FreeType twice, so that the FreeType we ship is linked against the HarfBuzz we ship.
    build_freetype

    if [[ -z "$IS_MOBILE" ]]; then
        # On some platforms there's no vendor-provided raqm, and we can't ship it due to
        # licensing, so there's no point building harfbuzz.
        build_harfbuzz

        # Now that HarfBuzz exists, build FreeType again against it.
        rm -rf freetype-$FREETYPE_VERSION freetype-stamp
        CFLAGS="$CFLAGS -DFT_CONFIG_OPTION_USE_HARFBUZZ" build_freetype
    fi
}

function create_meson_cross_config {
    cat << EOF > $WORKDIR/meson-cross.txt
[binaries]
pkg-config = '$PKG_CONFIG'
cmake = '$(which cmake)'
c = '$CC'
cpp = '$CXX'
strip = '$STRIP'

[built-in options]
c_args = '$CFLAGS -I$BUILD_PREFIX/include'
cpp_args = '$CXXFLAGS -I$BUILD_PREFIX/include'
c_link_args = '$CFLAGS -L$BUILD_PREFIX/lib'
cpp_link_args = '$CFLAGS -L$BUILD_PREFIX/lib'

[host_machine]
system = 'darwin'
subsystem = 'ios'
kernel = 'xnu'
cpu_family = '$(uname -m)'
cpu = '$(uname -m)'
endian = 'little'

EOF
}

# Perform all dependency builds in the build subfolder.
mkdir -p $WORKDIR
pushd $WORKDIR > /dev/null

# Any stuff that you need to do before you start building the wheels
# Runs in the root directory of this repository.
if [[ ! -d $WORKDIR/pillow-depends-main ]]; then
  if [[ ! -f $PROJECTDIR/pillow-depends-main.zip ]]; then
    echo "Download pillow dependency sources..."
    curl -fSL -o $PROJECTDIR/pillow-depends-main.zip https://github.com/python-pillow/pillow-depends/archive/main.zip
  fi
  echo "Unpacking pillow dependency sources..."
  untar $PROJECTDIR/pillow-depends-main.zip
fi

# Install necessary build tools from PyPI. We can't use the build-system.requires
# setting in pyproject.toml, because on all platforms except Android, cibuildwheel
# runs the before-build script before processing that setting.
#
# When cross-compiling, install for the build system, not the host system.
site_packages=$(python3 -c '
import sys
print(next(entry for entry in sys.path if entry.endswith("site-packages")))
')
cross_pth="$site_packages/_cross_venv.pth"
if [ -e "$cross_pth" ]; then
    mv "$cross_pth" "$cross_pth.disabled"
fi
python3 -m pip install cmake meson ninja
if [ -z "$IS_LINUX" ]; then
    python3 -m pip install pkgconf
fi
if [ -e "$cross_pth.disabled" ]; then
    mv "$cross_pth.disabled" "$cross_pth"
fi

if [ -z "$IS_LINUX" ]; then
    # This command only searches PKG_CONFIG_PATH.
    export PKG_CONFIG=$(which pkgconf)
    export PKG_CONFIG_LIBDIR=""  # https://github.com/pypackaging-native/pkgconf-pypi/issues/110#issuecomment-6402850060
    export PKG_CONFIG_PATH="$BUILD_PREFIX/lib/pkgconfig:$BUILD_PREFIX/share/pkgconfig"
fi

if [[ -n "$IS_MACOS" ]]; then
    # Ensure the basic structure of the build prefix directory exists.
    mkdir -p "$BUILD_PREFIX/bin"
    mkdir -p "$BUILD_PREFIX/lib"

    # Ensure that the default prefix used by CMake is the build prefix
    export CMAKE_PREFIX_PATH=$BUILD_PREFIX

    if [[ -n "$IS_IOS" ]]; then
        export AR="$(xcrun --find --sdk $IOS_SDK ar)"
        export CPP="$(xcrun --find --sdk $IOS_SDK clang) -E"
        export CC=$(xcrun --find --sdk $IOS_SDK clang)
        export CXX=$(xcrun --find --sdk $IOS_SDK clang++)
        export LD=$(xcrun --find --sdk $IOS_SDK ld)
        export STRIP=$(xcrun --find --sdk $IOS_SDK strip)

        CPPFLAGS="$CPPFLAGS --sysroot=$IOS_SDK_PATH"
        CFLAGS="-target $IOS_HOST_TRIPLE --sysroot=$IOS_SDK_PATH -mios-version-min=$IPHONEOS_DEPLOYMENT_TARGET"
        CXXFLAGS="-target $IOS_HOST_TRIPLE --sysroot=$IOS_SDK_PATH -mios-version-min=$IPHONEOS_DEPLOYMENT_TARGET"

        # Having IPHONEOS_DEPLOYMENT_TARGET in the environment causes problems
        # with some cross-building toolchains, because it introduces implicit
        # behavior into clang.
        unset IPHONEOS_DEPLOYMENT_TARGET

        # Now that we know CC etc., we can create a meson cross-configuration file
        create_meson_cross_config
    fi
fi

wrap_wheel_builder build

# A safety catch for iOS. iOS can't use dynamic libraries, but clang will prefer
# to link dynamic libraries to static libraries. The only way to reliably
# prevent this is to not have dynamic libraries available in the first place.
# The build process *shouldn't* generate any dylibs... but just in case, purge
# any dylibs that *have* been installed into the build prefix directory.
if [[ -n "$IS_IOS" ]]; then
    find "$BUILD_PREFIX" -name "*.dylib" -exec rm -rf {} \;
fi

# Return to the project root to finish the build
popd > /dev/null

# Append licenses
if git rev-parse --git-dir > /dev/null 2>&1; then
    IN_GIT_REPO=1
fi
(
    if [[ -n "$IN_GIT_REPO" ]]; then
        git show :LICENSE  # The colon means show staged content.
    else
        # docker-images runs this script outside of a Git repository.
        cat LICENSE
    fi
    for filename in wheels/dependency_licenses/*; do
        echo -e "\n\n----\n\n$(basename $filename | cut -f 1 -d '.')\n"
        cat $filename
    done
) > LICENSE.tmp

if [[ -z "$IN_GIT_REPO" ]] || git diff --exit-code LICENSE > /dev/null; then
    # LICENSE is unmodified. Replace it with the appended copy.
    mv LICENSE.tmp LICENSE
elif diff LICENSE.tmp LICENSE > /dev/null; then
    # Licenses have already been appended.
    rm LICENSE.tmp
else
    rm LICENSE.tmp
    echo "LICENSE contains unstaged changes. Either stage or restore this file," \
         "then try again."
    exit 1
fi
