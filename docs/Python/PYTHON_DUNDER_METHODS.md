# Python Well-Known Attributes (Dunder Methods)

Python "well-known" attributes, often called **dunder** (Double UNDERscore) methods or magic attributes, are special identifiers used by the Python interpreter to perform specific operations or provide metadata about objects.

## 1. Object Lifecycle and Comparison
- `__init__(self, ...)`: The initializer method, called when an instance is created.
- `__new__(cls, ...)`: The constructor method, called to create a new instance of a class.
- `__del__(self)`: The destructor method, called when an instance is about to be destroyed.
- `__repr__(self)`: Returns an "official" string representation of an object (ideally looks like valid Python code).
- `__str__(self)`: Returns a "friendly" or informal string representation of an object.
- `__eq__(self, other)`: Implements the equality operator `==`.
- `__ne__(self, other)`: Implements the inequality operator `!=`.
- `__lt__`, `__le__`, `__gt__`, `__ge__`: Implement comparison operators (`<`, `<=`, `>`, `>=`).
- `__hash__(self)`: Returns an integer hash value, used for dictionary keys and set elements.
- `__bool__(self)`: Implements truth value testing; returns `True` or `False`.
- `__format__(self, format_spec)`: Called by the `format()` built-in function and f-strings.

## 2. Attribute Access and Descriptors
- `__getattr__(self, name)`: Called when an attribute lookup has not found the attribute in the usual places.
- `__getattribute__(self, name)`: Called unconditionally to implement attribute accesses for instances of the class.
- `__setattr__(self, name, value)`: Called when an attribute assignment is attempted.
- `__delattr__(self, name)`: Called when an attribute deletion is attempted.
- `__dir__(self)`: Called when `dir()` is called on the object.
- `__get__`, `__set__`, `__delete__`: Used in descriptor classes to manage attribute access on other objects.
- `__slots__`: A list of strings that limits the attributes an instance can have, typically used for memory optimization.

## 3. Container/Sequence Methods
- `__len__(self)`: Returns the length of the container (called by `len()`).
- `__getitem__(self, key)`: Implements evaluation of `self[key]`.
- `__setitem__(self, key, value)`: Implements assignment to `self[key]`.
- `__delitem__(self, key)`: Implements deletion of `self[key]`.
- `__iter__(self)`: Returns an iterator for the container.
- `__next__(self)`: Returns the next item from an iterator.
- `__contains__(self, item)`: Implements the `in` operator.
- `__reversed__(self)`: Implements the `reversed()` built-in.
- `__index__(self)`: Called to implement `operator.index()`, and whenever Python needs an integer index (like in slicing).

## 4. Mathematical and Binary Operators
- `__add__`, `__sub__`, `__mul__`, `__truediv__`, `__floordiv__`, `__mod__`, `__pow__`: Implement standard arithmetic (`+`, `-`, `*`, `/`, `//`, `%`, `**`).
- `__radd__`, `__rsub__`, etc.: Reflected arithmetic operators (used when the left operand does not support the operation).
- `__iadd__`, `__isub__`, etc.: Augmented assignment operators (`+=`, `-=`, etc.).
- `__and__`, `__or__`, `__xor__`, `__lshift__`, `__rshift__`: Bitwise operators (`&`, `|`, `^`, `<<`, `>>`).
- `__neg__`, `__pos__`, `__abs__`, `__invert__`: Unary operators (`-`, `+`, `abs()`, `~`).
- `__matmul__`, `__rmatmul__`, `__imatmul__`: Matrix multiplication (`@`).
- `__divmod__`: Implements the `divmod()` built-in.
- `__round__`, `__ceil__`, `__floor__`, `__trunc__`: Implement rounding and truncation.

## 5. Context Managers and Callables
- `__enter__(self)`: Enter the runtime context related to an object (used in `with` statements).
- `__exit__(self, exc_type, exc_val, exc_tb)`: Exit the runtime context and handle exceptions if necessary.
- `__call__(self, ...)`: Allows an instance of a class to be called as a function.
- `__await__(self)`: Returns an iterator to implement awaitable objects.
- `__aiter__`, `__anext__`: Implement asynchronous iteration.
- `__aenter__`, `__aexit__`: Implement asynchronous context managers.

## 6. Introspection and Metaprogramming
- `__name__`: The name of the module, class, function, or method.
- `__qualname__`: The qualified name of the class or function.
- `__module__`: The name of the module in which the object was defined.
- `__doc__`: The documentation string (docstring).
- `__dict__`: A dictionary storing an object’s (writable) attributes.
- `__class__`: A reference to the class the instance belongs to.
- `__bases__`: A tuple containing the base classes of a class object.
- `__mro__`: A tuple of classes that are considered when looking for base classes during method resolution.
- `__subclasshook__(cls, subclass)`: Customizes `issubclass()`.
- `__init_subclass__(cls)`: Called whenever the containing class is subclassed.

## 7. Module and Environment Attributes
- `__file__`: The path to the file from which the module was loaded.
- `__cached__`: The path to the compiled bytecode file (`.pyc`).
- `__package__`: The name of the package the module is in.
- `__spec__`: The module spec used by the import system.
- `__loader__`: The loader object used by the import system.
- `__path__`: Sub-package search paths (for packages).
- `__all__`: List of public names exported by a module.
- `__annotations__`: Dictionary containing variable annotations.
- `__debug__`: A built-in constant that is true if Python was not started with an -O option.

## 8. Serialization and Pickling
- `__getstate__`: Returns the object's state to be pickled.
- `__setstate__(state)`: Restores the object's state during unpickling.
- `__reduce__`, `__reduce_ex__`: Low-level pickling protocols.
- `__getnewargs__`, `__getnewargs_ex__`: Arguments passed to `__new__` during unpickling.

## 9. Exception Attributes
- `__traceback__`: The traceback object associated with the exception.
- `__context__`: The previous exception in the chain (implicit).
- `__cause__`: The cause of the exception (explicitly set via `raise ... from`).
- `__notes__`: A list of notes added to the exception (Python 3.11+).

## 10. Generic Types
- `__class_getitem__(cls, item)`: Implements generic types for classes (used in `cls[item]`).
- `__orig_bases__`: Stores the original base classes of a generic class.
- `__parameters__`: Type parameters for generic classes.

## 11. Project-Specific Attributes (cgfx)
- `__caller_stack__`: Used in `cgfx` to store a sequence of stack frames for error reporting and tracing.
- `__default_of__`: A custom protocol used in this project to provide a default value for a given type or class.
