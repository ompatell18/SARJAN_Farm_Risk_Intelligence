package com.kshetrapal.coreapi.service;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;

/** Helpers for logging identifiers without writing them in clear (same scheme as the Python engine). */
public final class LogSafe {

    private LogSafe() {
    }

    /** Non-reversible 12-character reference for a parcel id. */
    public static String ref(String value) {
        if (value == null || value.isEmpty()) {
            return "-";
        }
        return sha256(value).substring(0, 12);
    }

    public static String sha256(String value) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest);
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException("SHA-256 unavailable", e);
        }
    }
}
