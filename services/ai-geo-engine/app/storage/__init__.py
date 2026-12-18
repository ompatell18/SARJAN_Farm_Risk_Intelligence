"""Result storage abstraction (Phase 5).

Only an in-memory backend exists. It is NOT durable: results disappear on restart and are not
shared between worker processes. A durable backend can be added later by implementing :class:`~app.storage.repository.ResultRepository`.
"""
