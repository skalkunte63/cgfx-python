### Strong Generic Types in Python

The `@generic` decorator in `cgfx\core\generics.py` enables **reified generics** for Python. Unlike standard Python generics (`typing.Generic`), which are erased at runtime, `@generic` ensures that specialized versions of generic classes (e.g., `Atomic[int]`) are distinct runtime type objects with their own identity and behavior, and that generic parameter symbols (`T`, `TResult`, ...) resolve to concrete types inside member bodies.

> **Naming note**: the decorator is `@generic`. It dispatches on its argument — classes go to `_makeGenerictype`, functions to `_makeGenericfunc` — so one decorator covers both generic types and generic functions.

---

#### 1. Core Mechanism: `@generic` and `_realizeGeneric`

When a class is decorated with `@generic`, its `__class_getitem__` is replaced with `_realizeGeneric`. Subscripting the class then performs the following:

*   **Argument Resolution**: Type arguments are bound to the class's parameters through a `_TypeMapping`, which pairs each `TypeVar` with its concrete argument and validates arity.
*   **Dynamic Class Creation**: It uses `types.new_class` to create a new, specialized class named descriptively (e.g., `MyGeneric[int]`), deriving from the (possibly re-based) generic definition.
*   **Trait Injection**: The new class receives `__origin__`, `__args__`, `__orig_class__`, `__type_params__`, `__qualname__`, `__module__`, and an empty `__slots__`.
*   **Caching**: Fully realized types are cached in `type_cache` under the key `(origin, args, outerType)`, so `MyGeneric[int] is MyGeneric[int]` and `isinstance` checks work correctly.
*   **Type Registration**: The new class is assigned into its parent module under its qualified name, which supports `cgfx.core.types.getOuterClass()` reflection and allows instances of realized types to be pickled.

Realized types remain members of their generic family: `isinstance(MyGeneric[int](), MyGeneric)` and `issubclass(MyGeneric[int], MyGeneric)` are both true, and the MRO interleaves realized and origin classes (`Mid[int] -> Mid -> Base[int] -> Base -> Generic -> object`).

**Requires PEP 695 syntax.** `_isParameterizedType` looks for `__type_params__` in the class's own `__dict__`, so only the native parameter-list form is accepted. The legacy `class C(Generic[T])` style is rejected with *"is not a generic type, '@generic' is not applicable"*.

```python
@generic
class Ok[T]: ...             # supported

@generic
class Legacy(Generic[T]): ...  # TypeError
```

#### 2. Closure Amendment: Bringing TypeVars to Life

This is the most powerful feature of the library. When a generic class is realized, `_amendClosures` and `_editMembers` walk the class's members; any member whose closure refers to a `TypeVar` (like `T`) is rebuilt with that cell pointing at the concrete type. An unresolvable parameter raises `TypeError: Unresolved reference to generic parameter '<name>'`, wrapped as *"Error realizing function ..."*.

Amended member kinds:
*   **Instance Methods**: Standard methods can use `T` in their body for `isinstance` checks, type instantiation, etc.
*   **Class Methods & Static Methods**: Decorated with `@classmethod` or `@staticmethod`, these also receive the amended closures.
*   **Properties**: `property` getters, setters, and deleters are specialized.
*   **Nested Classes**: Both generic and plain nested classes (see §4).

**Member coverage.** Amendment is applied to **every** member of the class: ordinary names, `_private` and name-mangled `__mangled` names, and all dunders alike. `__new__`, `__hash__`, the iteration protocol (`__iter__`, `__next__`), the container protocol (`__len__`, `__getitem__`, `__setitem__`, `__contains__`), the context-manager protocol (`__enter__`, `__exit__`), and the arithmetic dunders (`__add__`, ...) all see the concrete type.

```python
@generic
class Box[T]:
    def _default(m): return T()   # amended
    def __iter__(m): yield T      # also amended - no delegation needed
```

The one exception is the set of realization traits injected by `_realizeGeneric` itself — `__origin__`, `__args__`, `__orig_class__`, and `__type_params__` — which `_editMembers` skips via an explicit exclusion set. These hold types and tuples rather than closures, so there is nothing to amend, and amending them is actively harmful: `__origin__` holds the *unrealized* generic definition, which `amendMember` would wrap in a `_NestedType` descriptor, corrupting `_get_generic_origin` (and with it the `type_cache` key) for every generic that inherits from another generic. Keep the exclusion set as an exclusion set — do not widen amendment to cover these names.

**Example**:
```python
@generic
class Validator[T]:
    @staticmethod
    def is_valid(value) -> bool:
        # In standard Python, T would be a TypeVar here.
        # Here, it is the concrete type (e.g., int).
        return isinstance(value, T)
```

#### 3. Inheritance and Base Specialization

If a generic class inherits from another generic class, the realization process automatically handles the specialization of the entire hierarchy via `_remakeType`.

*   **Automatic Re-basing**: When `Derived[int]` is realized, if it inherits from `Base[T]`, the system creates a specialized `Base[int]` and makes it the parent of `Derived[int]`.
*   **Multi-level Chains**: `Derived[V] -> Mid[U] -> Base[T]` resolves every level, so a `Derived[int]` instance sees `int` for `T`, `U`, and `V` alike.
*   **Mixed Hierarchies**: It correctly handles classes that inherit from a partially or fully realized base (e.g. `class PartialMid[U](Base[int])` keeps `T = int` while `U` stays open).
*   **Undecorated Subclasses**: A subclass of a decorated generic (e.g. `class Derived[S](Base[S])` with no decorator of its own) inherits the realizing `__class_getitem__` and works without re-decoration.
*   **`super()` Support**: When the realized class does not inherit from the member's source class, `_editMembers` maps closure references from the source class to the new class, which is what keeps `super()` calls in amended methods working.

#### 4. Nested Type Specialization

Generic classes often contain nested classes. `@generic` ensures that these nested classes stay synchronized with the outer class's type parameters.

*   **Outer Type Awareness**: A nested class `Outer[T].Inner[U]` "sees" both `T` and `U`. The realization collects parameters from the full chain of enclosing parameterized types via `enumOuterClasses`.
*   **Lazy Realization**: Nested *generic* types are wrapped in `_NestedType` descriptors, which defer realization until they are subscripted.
*   **Plain Nested Classes**: A nested class with no parameters of its own is remade through `_remakeType` and has its members amended too, so it also sees the outer `T` — recursively, at any depth.
*   **Per-Outer Identity**: Because the cache key includes the enclosing type, `Outer[int].Inner[str]` and `Outer[bool].Inner[str]` are distinct classes.
*   **Shadowing**: A nested parameter may reuse the outer parameter's name (`Outer[T].Inner[T]`); the innermost binding wins.

**Example from `main.py`**:
```python
@generic
class Test[T]:
    @generic
    class _nested[Q]:
        def get_types(m):
            return (Q, T) # Both T (outer) and Q (inner) are realized
```

A nested generic must be reached through a **realized** outer type. `Outer.Inner[str]` (outer still unrealized) raises a `TypeError` for the unresolved outer parameter; use `Outer[int].Inner[str]`.

#### 5. Generic Functions

`@generic` also applies to PEP 695 generic functions. The decorator returns a factory whose `__class_getitem__` produces a closure-amended copy of the function, cached per argument tuple in a per-function `impl_cache`.

```python
@generic
def asType[T](obj: Any) -> T | None:
    return obj if istype(obj, T) else None

asType[int](5)      # 5
asType[int]("5")    # None
asType[int] is asType[int]   # True - cached
```

*   **Subscription is required**: calling the undecorated-looking factory directly (`asType(5)`) raises `TypeError: asType[T] expects 1 type argument(s)`.
*   **Arity is checked**: `asType[int, str]` raises with the expected and actual counts.
*   **Multiple parameters** are supported (`def f[S, T](x: S)`), as are `GenericAlias` arguments (`f[list[int]]`).
*   **Known gap**: the realized function keeps the origin's `__name__` (it is not renamed to `asType[int]`).
*   **Known gap**: `@generic` on a *method* with its own independent `TypeVar`s is not supported — the decorated method is picked up as a nested generic type and fails on use.

`cgfx.core.types.asType` and `cgfx.core.types.defaultOf` are the canonical in-tree examples.

#### 6. Utilities: `get_args` and `get_params`

The module provides helper functions to inspect generic types:
*   **`get_args(cls)`**: Returns the concrete type arguments as a tuple (e.g., `(int,)` for `Atomic[int]`, `(int, str)` for `Pair[int, str]`).
*   **`get_params(cls)`**: Returns the `TypeVar` parameters defined by the generic class. Realized classes retain their parameters, so this still reports `(T,)` for `MyGeneric[int]`.

> **Prefer `get_args` over `__args__`.** The injected `__args__` trait is passed through `unique()`, so it holds the **bare type** when there is exactly one argument (`MyGeneric[int].__args__ is int`) and a tuple otherwise (`Pair[int, str].__args__ == (int, str)`). `get_args` normalizes both to a tuple.

#### 7. Type Argument Forms

| Argument form | Supported | Notes |
| --- | --- | --- |
| Concrete class — `G[int]` | Yes | The common case. |
| Multiple args — `Pair[int, str]` | Yes | Arity validated against the parameter list. |
| `GenericAlias` — `G[list[int]]` | Yes | Passed through as the argument; `defaultOf` unwraps `__origin__`. |
| Realized generic — `G[G[int]]` | Yes | Names nest, e.g. `G[module.G[int]]`. |
| `TypeVar` — `G[X]` | Partial | Produces a still-unrealized `G[X]` that can be realized later (`G[X][int]`). Not cached, and closures are not amended until fully realized. |
| `typing.Any` | No | `TypeError: ... should not have 'Any' type arguments`. |
| `None` | No | `ArgumentError: Invalid type argument`. |
| `Ellipsis` (`...`) | No | `ArgumentError: Invalid type argument: Ellipsis`. |

#### 8. Current Limitations

These reflect the state of `generics.py` and mirror its own `#TODO` list.

**Type parameter features**
*   **`TypeVarTuple` (`[*Ts]`)**: not supported — the variadic parameter is counted as a single parameter, so arity validation rejects multiple arguments.
*   **`ParamSpec` (`[**P]`)**: no real support. It is treated as one ordinary parameter and will silently bind to whatever single argument is supplied.
*   **TypeVar defaults (`[T = str]`)**: the default is **not** applied. Explicit arguments work; omitting them leaves `T` unresolved as a `TypeVar`.
*   **TypeVar bounds / constraints (`[T: int]`)**: accepted but **not enforced** — `B[str]` realizes even against a `T: int` bound.
*   **Variance**: covariant/contravariant declarations are not honored (and `typing.TypeVar`-based declarations are rejected outright, per §1).

**Members not covered by amendment**
*   **Class-level attributes**: a plain assignment such as `TYPE = T` is not a closure and is left as the raw `TypeVar`. Expose the parameter through a method or property instead.
*   **Annotations**: `__annotations__` still contain the original `TypeVar`s; only closure cells are rewritten. Runtime annotation inspection sees `T`, not `int`.
*   **Realization traits**: `__origin__`, `__args__`, `__orig_class__`, and `__type_params__` are excluded by design — see §2.
*   **Non-function callables**: only plain functions, `classmethod`, `staticmethod`, and `property` are recognized; other descriptors and native callables pass through untouched.

**Other caveats**
*   **Unrealized instantiation is permitted**: `G()` succeeds and leaves `T` as a `TypeVar` rather than raising or defaulting to `object`.
*   **Thread safety**: neither `type_cache` nor a function's `impl_cache` is synchronized; concurrent first-realization of the same type is unguarded.
*   **Deferred `cgfx.strings` binding**: the module's internal `fmt()` cannot import `cgfx.strings.formatAsLine` at load time, because that would be circular (`cgfx.strings` -> `cgfx.core.types` -> `cgfx.core.generics`). It is therefore a stub that rebinds itself to `formatAsLine` on first call. The only residual constraint is that the first `fmt()` call must not occur while `cgfx.strings` is itself mid-import; no in-tree code path realizes a generic class during that window.

#### 9. Errors Reference

| Condition | Exception and message |
| --- | --- |
| `@generic` on a non-parameterized class | `TypeError: <cls> is not a generic type, '@generic' is not applicable` |
| `@generic` on a non-generic function | `TypeError: <fn> is not a generic function, '@generic' is not applicable` |
| Wrong argument count (class) | `TypeError: [(T,)] should have 1 type arguments` |
| Wrong argument count (function) | `TypeError: f[S, T] expects 2 type argument(s), got 1` |
| Calling an unsubscripted generic function | `TypeError: f[S, T] expects 2 type argument(s)` |
| Re-subscripting a realized type | `TypeError: G[int] is already realized or not supported` |
| `Any` as an argument | `TypeError: Generic arguments [...] should not have 'Any' type arguments` |
| `None` / `...` as an argument | `ArgumentError: Invalid type argument: ...` |
| Parameter not resolvable during amendment | `TypeError: Error realizing function '<fn>'` from `TypeError: Unresolved reference to generic parameter 'T'` |

---

### Impact: Treating Generic Parameters as Real Types

The primary impact is that generic parameter symbols (`T`, `TResult`, etc.) become **first-class runtime type objects**.

1.  **Runtime Type Operations**: Use `isinstance(obj, T)`, `issubclass(cls, T)`, or call `T()` directly.
2.  **Type-Driven Logic**: Pass `T` to other utilities (like `defaultOf[T]`) that expect real types.
3.  **True Specialization**: `type(obj)` returns a unique class like `Atomic[int]`, not the generic origin.
4.  **Reflection**: `__name__` and `__repr__` accurately reflect the concrete types, and realized types are reachable from their module (which also makes instances picklable).

In-tree consumers of this mechanism include `Atomic[T]` (`core/atomics.py`), `ThreadLocal[T]` (`core/threads.py`), `Lazy[TResult]` (`core/lazy.py`), `Map[TKey, V]` and `ConcurrentDict[K, V]` (`core/collections.py`), and the generic functions `asType[T]` and `defaultOf[T]` (`core/types.py`).

### Summary

The `@generic` decorator transforms Python's "erased" generics into **reified generics** for both classes and functions. By amending closures and automatically specializing inheritance hierarchies and nested types, it bridges the gap between static type definitions and runtime execution, allowing generic parameter symbols to behave as real type variables. Support currently centers on PEP 695 classes and functions with plain `TypeVar` parameters; variadic parameters, parameter defaults, bound enforcement, variance, and annotation rewriting remain open.
