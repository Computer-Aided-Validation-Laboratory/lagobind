const std = @import("std");

pub const PURE_DEFAULT_TOL: f64 = 1e-9;

pub const NormKind = enum {
    l1,
    l2,
    linf,
};

pub const Vec2 = struct {
    x: f64,
    y: f64,
};

pub fn vec2Add(first: Vec2, second: Vec2) Vec2 {
    return .{
        .x = first.x + second.x,
        .y = first.y + second.y,
    };
}

pub fn vectorNorm(values: []const f64, kind: NormKind) !f64 {
    if (values.len == 0) {
        return error.EmptyInput;
    }
    return switch (kind) {
        .l1 => blk: {
            var acc: f64 = 0.0;
            for (values) |val| {
                acc += @abs(val);
            }
            break :blk acc;
        },
        .l2 => blk: {
            var acc: f64 = 0.0;
            for (values) |val| {
                acc += val * val;
            }
            break :blk @sqrt(acc);
        },
        .linf => blk: {
            var max_val: f64 = 0.0;
            for (values) |val| {
                max_val = @max(max_val, @abs(val));
            }
            break :blk max_val;
        },
    };
}

pub fn axpyInPlace(alpha: f64, x_vals: []const f64, y_vals: []f64) !void {
    if (x_vals.len != y_vals.len) {
        return error.LengthMismatch;
    }
    for (0..y_vals.len) |ii| {
        y_vals[ii] = alpha * x_vals[ii] + y_vals[ii];
    }
}
