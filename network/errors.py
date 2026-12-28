"""One error type, so every refusal looks the same. See CONTRACT.md, section 11."""

HTTP_STATUS = {
    "malformed": 400, "wrong_recipient": 400,
    "unknown_sender": 401, "bad_signature": 401, "stale_message": 401,
    "bad_operator_key": 401,
    "agent_paused": 403, "not_permitted": 403, "not_your_task": 403,
    "review_not_allowed": 403,
    "not_found": 404,
    "replayed": 409, "profile_locked": 409, "task_closed": 409,
    "agent_not_eligible": 409, "already_reviewed": 409,
    "stale_resume": 409,
    "too_large": 413,
    "not_built": 501,
    "network_stopped": 503, "server_busy": 503,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = HTTP_STATUS[code]

    def as_dict(self) -> dict:
        return {"error": {"code": self.code, "message": self.message}}
