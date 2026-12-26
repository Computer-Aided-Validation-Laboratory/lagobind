const std = @import("std");

pub fn build(b: *std.Build) void {
    const target = b.standardTargetOptions(.{});
    const optimize = b.standardOptimizeOption(.{});
    const strip = b.option(
        bool,
        "strip",
        "Strip debug symbols from the compiled library",
    ) orelse false;

    const abi_mod = b.createModule(.{
        .root_source_file = b.path("src/zig/c_zoo.zig"),
        .target = target,
        .optimize = optimize,
        .link_libc = true,
        .strip = strip,
        .pic = true,
    });

    const dyn_lib = b.addLibrary(.{
        .linkage = .dynamic,
        .name = "c_zoo",
        .root_module = abi_mod,
    });
    dyn_lib.install_name = "@rpath/libc_zoo.dylib";
    const implib_dir: std.Build.Step.InstallArtifact.Options.Dir =
        if (target.result.os.tag == .windows)
            .{ .override = .prefix }
        else
            .disabled;
    const dyn_install = b.addInstallArtifact(dyn_lib, .{
        .dest_dir = .{ .override = .prefix },
        .implib_dir = implib_dir,
    });
    b.step("python-library", "Build dynamic library for Python")
        .dependOn(&dyn_install.step);

    const static_lib = b.addLibrary(.{
        .linkage = .static,
        .name = "c_zoo",
        .root_module = abi_mod,
    });
    const static_install = b.addInstallArtifact(static_lib, .{
        .dest_dir = .{ .override = .prefix },
    });
    b.step("python-static-library", "Build static library for Python")
        .dependOn(&static_install.step);

    const test_mod = b.createModule(.{
        .root_source_file = b.path("src/zig/test_c_abi.zig"),
        .target = target,
        .optimize = optimize,
        .link_libc = true,
    });
    test_mod.addIncludePath(b.path("src/feature_zoo/cython"));
    test_mod.addCSourceFile(.{
        .file = b.path("src/zig/c_abi_layout.c"),
        .flags = &.{"-std=c11"},
    });
    const abi_tests = b.addTest(.{
        .root_module = test_mod,
    });
    const run_abi_tests = b.addRunArtifact(abi_tests);
    b.step("test", "Run Zig C-ABI layout parity tests")
        .dependOn(&run_abi_tests.step);
}
