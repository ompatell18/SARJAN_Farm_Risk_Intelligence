package com.kshetrapal.coreapi.security;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.context.event.ApplicationReadyEvent;
import org.springframework.context.event.EventListener;
import org.springframework.stereotype.Component;

/**
 * Fails startup (or warns loudly) when {@code kshetrapal.security.cors-allowed-origins} is empty.
 *
 * <p>An empty list is safe (no browser can call cross-origin) but it also means the SPA cannot reach the API
 * from another host, which is a silent misconfiguration in production. Set
 * {@code KSHETRAPAL_SECURITY_REQUIRE_CORS=true} in production so a missing allow-list is a startup error.
 */
@Component
public class CorsStartupValidator {

    private static final Logger log = LoggerFactory.getLogger(CorsStartupValidator.class);

    private final SecurityProperties props;

    public CorsStartupValidator(SecurityProperties props) {
        this.props = props;
    }

    @EventListener(ApplicationReadyEvent.class)
    void checkAllowedOrigins() {
        if (!props.allowedOrigins().isEmpty()) {
            return;
        }
        String msg = "kshetrapal.security.cors-allowed-origins is empty: the SPA cannot call the API from another "
                + "host. Set KSHETRAPAL_CORS_ALLOWED_ORIGINS to the comma-separated list of browser origins.";
        if (props.requireCorsAllowedOrigins()) {
            throw new IllegalStateException(msg);
        }
        log.warn(msg);
    }
}
