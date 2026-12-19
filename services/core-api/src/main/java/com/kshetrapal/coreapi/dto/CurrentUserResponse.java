package com.kshetrapal.coreapi.dto;

import java.time.Instant;
import java.util.List;

/** The caller's identity as the API sees it (from the validated access token). Never echoes the token. */
public record CurrentUserResponse(String subject, String username, List<String> roles, Instant tokenExpiresAt) {
}
