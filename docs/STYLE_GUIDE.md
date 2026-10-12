
### Project Style Guide: `cgfx`

This document defines the coding standards and idiomatic patterns preferred for the `cgfx` package. Adhering to these rules ensures consistency, performance, and readability across the codebase.

#### 1. Core Philosophy
*   **Pythonic over Imperative**: Prefer built-in language features and functional patterns (list comprehensions, generators) over manual loops and state management.
*   **Fail Gracefully with Defaults**: Avoid excessive `try...except` blocks for routine operations. Use functions that provide default return values.
*   **Modular Encapsulation**: Keep logic separated into small, cohesive modules. Use module initializers (`__init__.py`) to define clear public APIs.

#### 2. Attribute Access and Error Handling
*   **`getattr()` with Defaults**: When accessing optional attributes, use the three-argument form of `getattr()` instead of a `try...except AttributeError` block.
    *   **Preferred**: `val = getattr(obj, "prop", None)`
    *   **Avoid**: 
        ```python
        try:
            val = obj.prop
        except AttributeError:
            val = None
        ```
*   **`next()` with Defaults**: When retrieving the first item from an iterator, use `next(it, default)` instead of a `try...except StopIteration` block.
    *   **Preferred**: `item = next(it, None)`
    *   **Avoid**:
        ```python
        try:
            item = next(it)
        except StopIteration:
            item = None
        ```

#### 3. Data Processing and Collections
*   **Comprehensions**: Use list, set, or dictionary comprehensions for creating collections from iterables. For simple unpacking or copying of an iterable into a list, use the star operator `[*iterable]`.
    *   **Preferred**: `[item.name for item in items if item.active]` or `[*items]`
    *   **Avoid**:
        ```python
        names = []
        for item in items:
            if item.active:
                names.append(item.name)
        ```
*   **Lazy Evaluation**: Use generator expressions or `yield` for processing large datasets to minimize memory footprint (e.g., in `_expand_tabs` or `format_hex_dump`).

#### 4. String Manipulation
*   **F-Strings**: Use f-strings for all string formatting.
*   **Delimiter Joining**: Use `"".join()` or `delimiter.join()` for concatenating sequences of strings.

#### 5. Class Design
*   **Method Receiver Name**: Use the identifier `m` as the name for the first argument of instance methods (the receiver) instead of the traditional `self`.
*   **Binary Operator Parameters**: For binary operator functions (e.g., `__eq__`, `__lt__`, `__lshift__`), use `that` as the name for the second parameter instead of the traditional `other`.
*   **Property Decorators**: Use `@property` and `@setter` for attribute encapsulation instead of getter/setter methods.
*   **Nested Classes**: Use nested classes for internal data structures or constants that are only relevant to the parent class (e.g., `LineEditor.Keys`).
*   **Static Methods**: Use `@staticmethod` for utility functions that belong to a class's namespace but do not require access to the instance or class state.

#### 6. Naming Conventions
*   **Public API**: Follow PascalCase for public-facing classes and methods if they mirror a specific domain (like CLI arguments `Name`, `Options`).
*   **Local Variables and Parameters**: Use camelCase for all local variables and function/method parameters (e.g., `cmdArgs`, `shellName`).
*   **Internal Helpers**: Prefix internal helper functions and variables with a single underscore `_` (e.g., `_to_single_string`).
*   **Private Members**: Use double underscores `__` for name mangling when preventing inheritance overrides is necessary.
*   **Builtin Aliases**: Import the isinstance function from builtins as 'istype'

#### 7. Dependencies and Imports
*   **Direct vs. Package Imports**: Modules within the same package should generally be exposed via the package's `__init__.py` to allow simplified imports (e.g., `from cgfx.shell import CmdArgs`).
*   **Module Identity**: For modules that serve as a cohesive package, the primary implementation should reside in a file named after the module itself (e.g., `cgfx/strings/strings.py` within the `cgfx.strings` package). This clarifies the core logic's location and aligns with the package's identity.

#### 8. Type Annotations
*   **Mandatory Type Hints**: Include type hints whenever possible in method signatures (parameters and return types) and type definitions (variables, attributes) to improve IDE autocompletion and static analysis.
*   **Standard Types**: Use the `typing` module or built-in collection types (e.g., `list[str]`, `dict[str, Any]`).

#### 9. Layout and Formatting
*   **Single-Statement Bodies**: For properties, functions, match cases, if & elif statements, or conditionals where the body is a single statement, it may be kept on the same line as the colon to improve conciseness.
    *   **Preferred**: `def Name(m) -> str: return m._name` or `case _: return False`
    *   **Avoid**:
        ```python
        def Name(m) -> str:
            return m._name
        ```
