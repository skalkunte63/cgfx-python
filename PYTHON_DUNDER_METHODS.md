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

## 2. Attribute Access and Descriptors
- `__getattr__(self, name)`: Called when an attribute lookup has not found the attribute in the usual places.
- `__getattribute__(self, name)`: Called unconditionally to implement attribute accesses for instances of the class.
- `__setattr__(self, name, value)`: Called when an attribute assignment is attempted.
- `__delattr__(self, name)`: Called when an attribute deletion is attempted.
- `__dir__(self)`: Called when `dir()` is called on the object.
- `__get__`, `__set__`, `__delete__`: Used in descriptor classes to manage attribute access on other objects.

## 3. Container/Sequence Methods
- `__len__(self)`: Returns the length of the container (called by `len()`).
- `__getitem__(self, key)`: Implements evaluation of `self[key]`.
- `__setitem__(self, key, value)`: Implements assignment to `self[key]`.
- `__delitem__(self, key)`: Implements deletion of `self[key]`.
- `__iter__(self)`: Returns an iterator for the container.
- `__next__(self)`: Returns the next item from an iterator.
- `__contains__(self, item)`: Implements the `in` operator.
- `__reversed__(self)`: Implements the `reversed()` built-in.

## 4. Mathematical and Binary Operators
- `__add__`, `__sub__`, `__mul__`, `__truediv__`, `__floordiv__`, `__mod__`, `__pow__`: Implement standard arithmetic (`+`, `-`, `*`, `/`, `//`, `%`, `**`).
- `__radd__`, `__rsub__`, etc.: Reflected arithmetic operators (used when the left operand does not support the operation).
- `__iadd__`, `__isub__`, etc.: Augmented assignment operators (`+=`, `-=`, etc.).
- `__and__`, `__or__`, `__xor__`, `__lshift__`, `__rshift__`: Bitwise operators (`&`, `|`, `^`, `<<`, `>>`).

## 5. Context Managers
- `__enter__(self)`: Enter the runtime context related to an object (used in `with` statements).
- `__exit__(self, exc_type, exc_val, exc_tb)`: Exit the runtime context and handle exceptions if necessary.

## 6. Callable Objects
- `__call__(self, ...)`: Allows an instance of a class to be called as a function.

## 7. Module and Class Metadata
- `__name__`: The name of the module or class.
- `__module__`: The name of the module in which a class or function was defined.
- `__doc__`: The documentation string (docstring) of the object.
- `__dict__`: A dictionary or other mapping object used to store an object’s (writable) attributes.
- `__class__`: A reference to the class instance belongs to.
- `__slots__`: A list of strings that limits the attributes an instance can have, typically used for memory optimization.
- `__file__`: The path to the file from which the module was loaded.
- `__all__`: A list of public names exported by a module when `from module import *` is used.
- `__path__`: Used by packages to specify sub-package search paths.
- `__package__`: The name of the package the module is in.
- `__cached__`: The path to the compiled bytecode file.
- `__annotations__`: A dictionary containing variable annotations collected during module or class body execution.
- `__annotate__`: A function used to retrieve annotations lazily (introduced in PEP 649, Python 3.14+).
- `__orig_class__`: Used by the `typing` module to store the original generic class and its type arguments.
- `__traceback__`: An attribute of exception objects that stores the stack trace at the point the exception was raised.

## 8. Async Methods
- `__await__(self)`: Returns an iterator to implement awaitable objects.
- `__aiter__`, `__anext__`: Implement asynchronous iteration.
- `__aenter__`, `__aexit__`: Implement asynchronous context managers.

## 9. Generic Types
- `__class_getitem__(cls, item)`: Implements generic types for classes (used in `cls[item]`).

## 10. Project-Specific Attributes
- `__caller_stack__`: Used in `cgfx` to store a sequence of stack frames for error reporting and tracing.
- `__default_of__`: A custom protocol used in this project to provide a default value for a given type or class.
