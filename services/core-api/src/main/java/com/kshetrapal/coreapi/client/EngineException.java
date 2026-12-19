package com.kshetrapal.coreapi.client;

import java.util.List;

/**
 * The engine could not provide a usable assessment. The message is for logs; {@code publicDetails}
 * (only for REJECTED_REQUEST) are the engine's field-level validation messages, safe to show callers.
 */
public class EngineException extends RuntimeException {

    public enum Kind {
        /** Connection refused / host unreachable / connect timeout. */
        UNAVAILABLE,
        /** No response within the read timeout. */
        TIMEOUT,
        /** The engine answered with a server error (5xx) or an unknown error document. */
        ENGINE_ERROR,
        /** The response is not a well-formed, internally consistent assessment. */
        INVALID_RESPONSE,
        /** The engine rejected the request as invalid (FastAPI request validation, HTTP 422). */
        REJECTED_REQUEST
    }

    private final Kind kind;
    private final List<String> publicDetails;

    public EngineException(Kind kind, String message) {
        this(kind, message, List.of(), null);
    }

    public EngineException(Kind kind, String message, List<String> publicDetails, Throwable cause) {
        super(message, cause);
        this.kind = kind;
        this.publicDetails = List.copyOf(publicDetails);
    }

    public Kind kind() { return kind; }
    public List<String> publicDetails() { return publicDetails; }
}
