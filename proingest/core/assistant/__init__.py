"""Ask, the assistant: a local model that talks Ben through a turnover (ASSISTANT_PLAN.md).

macOS on Apple Silicon only (user, 2026-12-02: "This only needs to exist in the macos
version"), and only when a model is installed: without one the app is the app it was
(plan A1). Everything here is Qt-free and testable on Linux; the model itself is the one
part that is not, and it is imported only by the model process (`mlx_backend`), never here.
"""
