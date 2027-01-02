cmake_minimum_required(VERSION 3.13)
project(lzcc_omp_check LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(OpenMP REQUIRED)

add_executable(omp_probe ../parallel_a.cpp ../parallel_b.cpp)
target_link_libraries(omp_probe PRIVATE OpenMP::OpenMP_CXX)
