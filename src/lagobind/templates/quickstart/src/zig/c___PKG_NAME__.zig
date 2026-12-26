const std = @import("std");

pub const __UPPER_NAME___OK: c_int = 0;
pub const __UPPER_NAME___ERR_INVALID_ARG: c_int = 1;
pub const __UPPER_NAME___DEFAULT_SCALE: f64 = 2.0;

threadlocal var last_error_msg: [256:0]u8 = std.mem.zeroes([256:0]u8);

fn setLastError(msg: []const u8) void {
    const copy_len = @min(msg.len, last_error_msg.len - 1);
    @memcpy(last_error_msg[0..copy_len], msg[0..copy_len]);
    last_error_msg[copy_len] = 0;
}

/// A 2D point passed across the C ABI.
pub const CPoint = extern struct {
    x: f64,
    y: f64,
};

pub export fn __PKG_NAME___last_error() [*:0]const u8 {
    return &last_error_msg;
}

pub export fn __PKG_NAME___add_scaled(
    lhs: f64,
    rhs: f64,
    scale: f64,
    clamp_non_neg: bool,
) f64 {
    const result = (lhs + rhs) * scale;
    if (clamp_non_neg and result < 0.0) {
        return 0.0;
    }
    return result;
}

pub export fn __PKG_NAME___point_distance(
    first: CPoint,
    second: *const CPoint,
) f64 {
    const delta_x = first.x - second.x;
    const delta_y = first.y - second.y;
    return @sqrt(delta_x * delta_x + delta_y * delta_y);
}

pub export fn __PKG_NAME___scale_array(
    values: [*c]f64,
    count: usize,
    factor: f64,
) c_int {
    if (values == null) {
        setLastError("values pointer must not be null");
        return __UPPER_NAME___ERR_INVALID_ARG;
    }
    for (0..count) |ii| {
        values[ii] *= factor;
    }
    return __UPPER_NAME___OK;
}
