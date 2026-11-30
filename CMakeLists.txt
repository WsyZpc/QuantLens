cmake_minimum_required(VERSION 3.25)
project(QuantLens LANGUAGES CXX)

add_library(quantlens_core STATIC core/engine/application.cpp)
target_compile_features(quantlens_core PUBLIC cxx_std_20)
target_include_directories(quantlens_core PUBLIC core/include)
set_target_properties(quantlens_core PROPERTIES CXX_EXTENSIONS OFF)

find_package(Qt6 6.12 REQUIRED COMPONENTS Widgets PrintSupport)

qt_add_executable(QuantLensApp ui/main_window/main.cpp)
target_link_libraries(QuantLensApp PRIVATE quantlens_core Qt6::Widgets Qt6::PrintSupport)
set_target_properties(QuantLensApp PROPERTIES
    CXX_EXTENSIONS OFF
    WIN32_EXECUTABLE TRUE
)

if(CMAKE_GENERATOR MATCHES "^Visual Studio")
    set_property(DIRECTORY PROPERTY VS_STARTUP_PROJECT QuantLensApp)
    set_target_properties(QuantLensApp PROPERTIES
        VS_DEBUGGER_ENVIRONMENT "PATH=$<TARGET_FILE_DIR:Qt6::Core>;%PATH%"
        VS_DEBUGGER_WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
    )
endif()
