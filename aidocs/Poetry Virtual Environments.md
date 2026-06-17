Poetry creates a highly structured environment that ensures your script has access to all its dependencies and the project itself. When you run your script via the Poetry virtual environment (or through `poetry run`), several key elements work together:

### 1. Isolated Virtual Environment
Poetry creates a standalone virtual environment (usually in `%LocalAppData%\pypoetry\Cache\virtualenvs\`). This environment includes:
*   **Private Interpreter**: A copy (or shim) of the `python.exe` that is configured to only look at specific library paths.
*   **Dedicated `site-packages`**: A directory containing exactly the versions of libraries specified in your `pyproject.toml` (like `atomics` and `pytest`), preventing conflicts with other Python projects on your system.

### 2. Dependency Management (`pyproject.toml` and `poetry.lock`)
*   **`pyproject.toml`**: Defines the "source of truth" for what your project needs.
*   **`poetry.lock`**: Ensures that every person (or environment) running the project uses the exact same versions of every sub-dependency, making the setup reproducible.

### 3. Editable Project Path (`.pth` files)
Poetry makes your local project code importable by adding a `.pth` file (e.g., `cgfx.pth`) to the virtual environment's `site-packages`. 
*   In your case, `cgfx.pth` contains the path `E:/git/cgpackage`.
*   This is why `import cgfx` works when using the Poetry environment but fails with global Python—the global Python doesn't know that `E:/git/cgpackage` should be part of the search path.

### 4. Path Configuration (`sys.path`)
When the Poetry-managed Python starts, it automatically populates `sys.path` with:
1.  The project root (enabling imports of your own modules).
2.  The virtual environment's `site-packages` (enabling imports of installed dependencies).
3.  The standard Python library.

### 5. Environment Activation Scripts
Poetry provides `activate` scripts (found in the `Scripts` folder) that temporarily modify your terminal's `PATH` environment variable. When activated, the command `python` points directly to the virtual environment's interpreter instead of the system-wide one.

### Summary
The reason `python main.py` fails while the full path to the Poetry executable works is that the **Poetry environment provides the "glue"** (via `.pth` files and isolated `site-packages`) that connects your code to its dependencies. Without that environment active, Python has no way of knowing where `atomics` or your `cgfx` package is located.