from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: Any = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details
        super().__init__(message)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found", details: Any = None) -> None:
        super().__init__(code="not_found", message=message, status_code=404, details=details)


class PermissionDenied(AppError):
    def __init__(self, message: str = "Permission denied", details: Any = None) -> None:
        super().__init__(code="permission_denied", message=message, status_code=403, details=details)


class ValidationFailed(AppError):
    def __init__(self, message: str = "Validation failed", details: Any = None) -> None:
        super().__init__(code="validation_failed", message=message, status_code=422, details=details)


class ConflictError(AppError):
    def __init__(self, message: str = "Resource conflict", details: Any = None) -> None:
        super().__init__(code="conflict", message=message, status_code=409, details=details)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        )
