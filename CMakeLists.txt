cmake_minimum_required(VERSION 3.16)

project(file VERSION 0.1 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Qt6 REQUIRED COMPONENTS Quick QuickControls2 QuickDialogs2)

qt_standard_project_setup(REQUIRES 6.10)

# Content of downloaded design from Figma to Qt or similar
if(EXISTS "${CMAKE_CURRENT_LIST_DIR}/importedcontent/CMakeLists.txt")
    add_subdirectory(${CMAKE_CURRENT_LIST_DIR}/importedcontent)
endif()

qt_add_executable(appfile
    main.cpp
    backend.cpp
    backend.h
    pipechannel.cpp
    pipechannel.h
    PipeThread.cpp
    PipeThread.h
    scanthread.cpp
    scanthread.h
    findthread.cpp
    findthread.h
)

qt_add_qml_module(appfile
    URI file
    QML_FILES
    Main.qml
    RESOURCES
    fonts/Saira.ttf
    fonts/Saira-OFL.txt
)

# Qt for iOS sets MACOSX_BUNDLE_GUI_IDENTIFIER automatically since Qt 6.1.
# If you are developing for iOS or macOS you should consider setting an
# explicit, fixed bundle identifier manually though.
set_target_properties(appfile PROPERTIES
    #    MACOSX_BUNDLE_GUI_IDENTIFIER com.example.appfile
    MACOSX_BUNDLE_BUNDLE_VERSION ${PROJECT_VERSION}
    MACOSX_BUNDLE_SHORT_VERSION_STRING ${PROJECT_VERSION_MAJOR}.${PROJECT_VERSION_MINOR}
    MACOSX_BUNDLE TRUE
    WIN32_EXECUTABLE TRUE
)

target_link_libraries(appfile
    PRIVATE Qt6::Quick Qt6::QuickControls2 Qt6::QuickDialogs2
)

install(TARGETS appfile
    BUNDLE DESTINATION .
    LIBRARY DESTINATION ${CMAKE_INSTALL_LIBDIR}
    RUNTIME DESTINATION ${CMAKE_INSTALL_BINDIR}
)
