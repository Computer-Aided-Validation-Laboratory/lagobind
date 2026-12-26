const std = @import("std");

pub const Real = f64;

pub const ZOO_OK: c_int = 0;
pub const ZOO_ERR_NULL: c_int = 1;
pub const ZOO_ERR_RANGE: c_int = 2;
pub const ZOO_MAX_CHANNELS: u32 = 4;
pub const ZOO_DEFAULT_GAIN: Real = 1.5;

/// Processing mode for the feature zoo.
pub const ZMode = enum(u32) {
    linear = 0,
    squared = 1,
    clamped = 2,
};

/// Union payload demonstrating extern union layout.
pub const ZPayload = extern union {
    as_f64: f64,
    as_u64: u64,
    as_bytes: [8]u8,
};

/// Struct with defaults, inline comments, nested arrays, and aliases.
pub const ZConfig = extern struct {
    mode: ZMode = .linear, // active processing mode
    flags: u32 = 0, // bitmask flags
    gain: Real = 1.0,
    enabled: bool = true,
    matrix: [2][3]f64,
    payload: ZPayload,
};

const HandleState = struct {
    accumulator: f64,
    steps: u64,
};

pub export fn zoo_create(initial: f64) ?*anyopaque {
    const state = std.heap.c_allocator.create(HandleState) catch return null;
    state.* = .{
        .accumulator = initial,
        .steps = 0,
    };
    return @ptrCast(state);
}

pub export fn zoo_step(handle: ?*anyopaque, delta: f64) c_int {
    const raw = handle orelse return ZOO_ERR_NULL;
    const state: *HandleState = @ptrCast(@alignCast(raw));
    state.accumulator += delta;
    state.steps += 1;
    return ZOO_OK;
}

pub export fn zoo_value(handle: ?*const anyopaque, out_val: ?*f64) c_int {
    const raw = handle orelse return ZOO_ERR_NULL;
    const out = out_val orelse return ZOO_ERR_NULL;
    const state: *const HandleState = @ptrCast(@alignCast(raw));
    out.* = state.accumulator;
    return ZOO_OK;
}

pub export fn zoo_destroy(handle: ?*anyopaque) void {
    const raw = handle orelse return;
    const state: *HandleState = @ptrCast(@alignCast(raw));
    std.heap.c_allocator.destroy(state);
}

pub export fn zoo_eval_config(cfg: *const ZConfig, input: Real) Real {
    if (!cfg.enabled) {
        return 0.0;
    }
    var mat_sum: f64 = 0.0;
    for (0..2) |ii| {
        for (0..3) |jj| {
            mat_sum += cfg.matrix[ii][jj];
        }
    }
    const base = input * cfg.gain + mat_sum;
    return switch (cfg.mode) {
        .linear => base,
        .squared => base * base,
        .clamped => @min(@max(base, 0.0), 100.0),
    };
}

pub export fn zoo_apply_callback(
    values: [*c]f64,
    count: usize,
    cb: ?*const fn (val: f64, user_data: ?*anyopaque) callconv(.c) f64,
    user_data: ?*anyopaque,
) c_int {
    if (values == null or cb == null) {
        return ZOO_ERR_NULL;
    }
    const func = cb.?;
    for (0..count) |ii| {
        values[ii] = func(values[ii], user_data);
    }
    return ZOO_OK;
}
