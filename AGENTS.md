# Agent Instructions — Lagobind

Lagobind provides Python bindings for Zig via Cython. For rabbits.

The primary engineering objectives are correctness, robustness, generality and maintainability. Performance is secondary to these objectives.

## 1. Development approach

- Follow the user's current task and implementation plan. Do not expand scope without a concrete reason.
- Favour simple, explicit implementations. Avoid speculative abstractions, excessive indirection and unnecessary helpers.
- Solve the general problem rather than special-casing the current example. Do not introduce brittle hacks or workarounds that conceal underlying defects.
- Breaking changes are acceptable during active development; prefer clean, consistent APIs over compatibility shims.
- Do not update documentation, examples or unrelated docstrings unless explicitly requested.

## 2. Robustness and correctness

- Treat Zig, C ABI, Cython and Python boundaries as explicit contracts. Preserve type semantics, calling conventions, memory layout, alignment, ownership, lifetime and error behaviour.
- Use structured parsing and semantic information where available. Do not rely on incidental formatting, declaration order, naming patterns or fragile text matching to interpret source code.
- Design for valid variations in supported constructs, including nested types, aliases, qualifiers, pointer indirection and declaration dependencies where applicable.
- Define the supported input domain explicitly. Reject unsupported or ambiguous constructs with actionable diagnostics; never silently omit declarations, guess types or generate knowingly incorrect bindings.
- Validate inputs and intermediate representations at appropriate boundaries. Handle empty inputs, malformed declarations, naming collisions, invalid identifiers and missing dependencies explicitly.
- Keep generated output deterministic, reproducible and independent of incidental filesystem ordering or machine-specific paths.
- Fix defects at their root cause. Do not patch generated output manually or add exceptions tied to individual downstream projects.
- Keep parsing, semantic analysis, type mapping and code generation logically separate without introducing unnecessary abstraction.
- Avoid undefined behaviour, dangling references, accidental copies and implicit ownership transfers. Make resource cleanup and error propagation explicit.

## 3. Code quality and Python style

Follow the [CAVL style guides](https://github.com/Computer-Aided-Validation-Laboratory/styleguides), particularly the [Python style guide](https://github.com/Computer-Aided-Validation-Laboratory/styleguides/blob/main/guides/python_style_guide.md).

- Use descriptive snake_case verb names for functions, descriptive variables and PascalCase noun names for classes. Prefix abstract interfaces with `I`, enums with `E`, and use `UPPER_SNAKE_CASE` for constants.
- Type all function parameters, return values and public attributes. Avoid `Any`; use modern union syntax and enums for finite sets of options.
- Prefer explicit APIs, keyword-only configuration, guard clauses and straightforward control flow. Avoid redundant booleans and clever expressions.
- Prefer plain functions, composition and `@dataclass(slots=True)` for structured data. Inheritance is restricted to pure abstract interfaces; no implementation inheritance, multiple inheritance or mix-ins.
- Avoid unnecessary helpers, decorators and lambdas. Do not use operator overloading, `@property`, metaclasses, monkey patching, custom attribute access, name mangling, dynamic attributes, wildcard imports, `eval()` or `exec()`.
- Avoid hidden side effects, mutable global state and silent mutation of caller-owned inputs. Fail explicitly with clear exceptions; do not use exceptions for normal control flow.
- Use `pathlib.Path`, Ruff (88-character lines), Pyright, shallow public imports and conservative dependencies.
- Follow the relevant language and ABI conventions in generated code; do not apply Python-specific rules blindly to Cython or Zig output.

## 4. Context and implementation

- Inspect user-specified reference modules and examples first. Otherwise, inspect a narrowly scoped related module.
- Minimise unnecessary file reads, tool calls and output. Use targeted searches and expand exploration only when a concrete dependency requires it.
- Establish the implementation approach before substantial changes. Follow agreed architectural decisions unless a concrete problem justifies revisiting them.
- Prefer coherent batches of changes and deterministic transformations for mechanical refactoring.
- Avoid unrelated clean-up, speculative redesign and unsolicited polishing.

## 5. Testing and verification

- Test behaviour and correctness rather than implementation details. Add focused regression tests for every corrected defect.
- Test the general class of inputs, not just the example that exposed a defect. Include representative valid, boundary, malformed and unsupported inputs.
- Use parametrised tests and systematic combinations of supported constructs where practical. Use property-based testing where meaningful invariants can be defined.
- Verify parsing, type mapping and generation independently, then verify the complete Zig–Cython–Python pipeline by compiling, importing and executing representative generated bindings.
- Verify ABI-sensitive behaviour, including type widths, signedness, layout, ownership, lifetimes and error propagation where applicable. Successful compilation alone is not evidence of correct bindings.
- Test deterministic generation and meaningful diagnostics. Do not weaken assertions or alter fixtures merely to make failing tests pass.
- Use the project Python environment and test harness where available. Run the smallest relevant test selection during development and broader integration tests when appropriate.
- Report the tests actually run, results and outstanding failures. Never claim untested platform or construct support.

## 6. Communication

- Keep responses concise. Avoid narrating routine operations or repeating implementation plans.
- Raise genuine architectural ambiguities before substantial implementation.
- Summarise changed files, verification results, limitations and outstanding issues on completion.
- Stop when the requested work is complete.
