package com.kshetrapal.coreapi.security;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.web.access.AccessDeniedHandler;
import org.springframework.stereotype.Component;

/** 403 raised inside the security filter chain (URL rules). Method-level denials go through GlobalExceptionHandler. */
@Component
public class ProblemAccessDeniedHandler implements AccessDeniedHandler {

    public static final String DETAIL = "Your role does not permit this action";
    private final SecurityProblemWriter writer;
    private final AccessDeniedRecorder recorder;

    public ProblemAccessDeniedHandler(SecurityProblemWriter writer, AccessDeniedRecorder recorder) {
        this.writer = writer;
        this.recorder = recorder;
    }

    @Override
    public void handle(HttpServletRequest request, HttpServletResponse response, AccessDeniedException ex)
            throws IOException {
        recorder.record(request, "URL_RULE");
        writer.write(request, response, HttpStatus.FORBIDDEN, "ACCESS_DENIED", DETAIL);
    }
}
