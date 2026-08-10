from cgfx.core.core import Try
from cgfx.core.errors import errors

def test_try_success():
    def action(): return "success"
    assert Try(action) == "success"

def test_try_success_with_args():
    def action(a, b): return a + b
    assert Try(action, 1, 2) == 3

def test_try_failure_with_handler():
    def action(): raise ValueError("oops")
    def handler(err): return str(err)
    assert Try(action, onErr=handler) == "oops"

def test_try_includes_caller_stack():
    import traceback
    def action():
        raise ValueError("inner error")
    
    captured_err = None
    def handler(err):
        nonlocal captured_err
        captured_err = err
    
    Try(action, onErr=handler)
    
    formatted = errors.format(captured_err)
    
    # The formatted error should contain 'test_try_includes_caller_stack' 
    # as it is where Try was invoked.
    assert "test_try_includes_caller_stack" in formatted

def test_try_failure_no_handler():
    def action(): raise ValueError("oops")
    assert Try(action) is None

def test_try_with_errors_ignore():
    def action(): raise ValueError("oops")
    assert Try(action, onErr=errors.Ignore) is True

def test_try_with_errors_throw():
    import pytest
    def action(): raise ValueError("oops")
    with pytest.raises(ValueError, match="oops"):
        Try(action, onErr=errors.Throw)

def test_try_lambda_action():
    assert Try(lambda: "success") == "success"

def test_try_lambda_action_with_args():
    assert Try(lambda a, b: a + b, 1, 2) == 3

def test_try_lambda_handler():
    assert Try(lambda: 1/0, onErr=lambda err: "error") == "error"
