package com.kshetrapal.coreapi.security;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.oauth2.core.OAuth2AuthenticationException;
import org.springframework.security.web.AuthenticationEntryPoint;
import org.springframework.stereotype.Component;

/**
 * 401 for a missing, malformed, expired, wrongly signed or otherwise invalid bearer token. The response says
 * only whether a token was missing or rejected; the precise validation failure is logged (without the token).
 */
@Component
public class ProblemAuthenticationEntryPoint implements AuthenticationEntryPoint {

    private static final Logger log = LoggerFactory.getLogger(ProblemAuthenticationEntryPoint.class);
    private final SecurityProblemWriter writer;

    public ProblemAuthenticationEntryPoint(SecurityProblemWriter writer) {
        this.writer = writer;
    }

    @Override
    public void commence(HttpServletRequest request, HttpServletResponse response, AuthenticationException ex)
            throws IOException {
        boolean tokenPresented = ex instanceof OAuth2AuthenticationException;
        if (tokenPresented) {
            String error = ((OAuth2AuthenticationException) ex).getError().getErrorCode();
            log.info("authentication rejected error={} cause={}", error, rootCause(ex));
            response.setHeader(HttpHeaders.WWW_AUTHENTICATE, "Bearer realm=\"kshetrapal\", error=\"invalid_token\"");
            writer.write(request, response, HttpStatus.UNAUTHORIZED, "INVALID_TOKEN",
                    "The access token is invalid, expired or not issued for this API");
        } else {
            response.setHeader(HttpHeaders.WWW_AUTHENTICATE, "Bearer realm=\"kshetrapal\"");
            writer.write(request, response, HttpStatus.UNAUTHORIZED, "UNAUTHENTICATED",
                    "Authentication required: send a Keycloak access token as 'Authorization: Bearer <token>'");
        }
    }

    /** Root cause class and message (validator / Nimbus messages name the failed check, never the token). */
    static String rootCause(Throwable t) {
        Throwable r = t;
        while (r.getCause() != null && r.getCause() != r) {
            r = r.getCause();
        }
        String msg = r.getMessage() == null ? "" : r.getMessage().replaceAll("[\\r\\n]", " ");
        if (msg.contains("eyJ")) {   // defensive: never log anything token-shaped
            msg = "";
        }
        return r.getClass().getSimpleName() + (msg.isEmpty() ? "" : ": " + (msg.length() > 160 ? msg.substring(0, 160) : msg));
    }
}
