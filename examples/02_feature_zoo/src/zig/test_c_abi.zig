const std = @import("std");
const c_zoo = @import("c_zoo.zig");

extern fn zooTestAbiLayout(index: usize) usize;

test "ZPayload and ZConfig layout matches C compiler" {
    const expected = [_]usize{
        @sizeOf(c_zoo.ZPayload),
        @alignOf(c_zoo.ZPayload),
        @sizeOf(c_zoo.ZConfig),
        @alignOf(c_zoo.ZConfig),
        @offsetOf(c_zoo.ZConfig, "mode"),
        @offsetOf(c_zoo.ZConfig, "flags"),
        @offsetOf(c_zoo.ZConfig, "gain"),
        @offsetOf(c_zoo.ZConfig, "enabled"),
        @offsetOf(c_zoo.ZConfig, "matrix"),
        @offsetOf(c_zoo.ZConfig, "payload"),
    };
    for (expected, 0..) |zig_val, ii| {
        const c_val = zooTestAbiLayout(ii);
        try std.testing.expectEqual(c_val, zig_val);
    }
}
