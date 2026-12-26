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
        .root_source_file = b.path("src/zig/c___PKG_NAME__.zig"),
        .target = target,
        .optimize = optimize,
        .link_libc = true,
        .strip = strip,
        .pic = true,
    });

    const dyn_lib = b.addLibrary(.{
        .linkage = .dynamic,
        .name = "c___PKG_NAME__",
        .root_module = abi_mod,
    });
    dyn_lib.install_name = "@rpath/libc___PKG_NAME__.dylib";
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
        .name = "c___PKG_NAME__",
        .root_module = abi_mod,
    });
    const static_install = b.addInstallArtifact(static_lib, .{
        .dest_dir = .{ .override = .prefix },
    });
    b.step("python-static-library", "Build static library for Python")
        .dependOn(&static_install.step);
}
