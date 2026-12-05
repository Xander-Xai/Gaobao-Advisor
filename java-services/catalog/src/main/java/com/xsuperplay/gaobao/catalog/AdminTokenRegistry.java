package com.xsuperplay.gaobao.catalog;

import tools.jackson.core.type.TypeReference;
import tools.jackson.databind.ObjectMapper;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Optional;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

/**
 * Server-side admin token registry.
 *
 * Tokens come only from the {@code CATALOG_ADMIN_TOKENS} environment variable,
 * shaped as {@code {"<token>":{"actor":"...","role":"operator"}}}. Clients can
 * never self-declare a role. Tokens are stored as SHA-256 digests and are never
 * logged; an empty or malformed registry fails closed (every request 401).
 */
@Component
public class AdminTokenRegistry {
    private static final Logger log = LoggerFactory.getLogger(AdminTokenRegistry.class);
    private static final Map<String, String> ALLOWED_ROLES = Map.of(
            "operator", "operator",
            "reviewer", "reviewer",
            "publisher", "publisher",
            "admin", "admin",
            "viewer", "viewer");

    private final Map<String, AdminPrincipal> byTokenHash;

    public AdminTokenRegistry(
            @Value("${CATALOG_ADMIN_TOKENS:}") String rawTokens,
            ObjectMapper objectMapper) {
        this.byTokenHash = load(rawTokens, objectMapper);
    }

    private static Map<String, AdminPrincipal> load(String rawTokens, ObjectMapper objectMapper) {
        if (rawTokens == null || rawTokens.isBlank()) {
            return Map.of();
        }
        try {
            Map<String, Map<String, String>> parsed =
                    objectMapper.readValue(rawTokens, new TypeReference<Map<String, Map<String, String>>>() {});
            Map<String, AdminPrincipal> result = new LinkedHashMap<>();
            parsed.forEach((token, value) -> {
                if (token == null || token.isBlank() || value == null) {
                    return;
                }
                String actor = value.get("actor");
                String role = value.get("role");
                if (actor == null || actor.isBlank() || role == null || !ALLOWED_ROLES.containsKey(role)) {
                    log.warn("Ignoring admin token entry with invalid actor/role");
                    return;
                }
                result.put(sha256(token), new AdminPrincipal(actor, role));
            });
            return Map.copyOf(result);
        } catch (Exception exc) {
            log.error("CATALOG_ADMIN_TOKENS is malformed; admin API fails closed ({})", exc.getClass().getSimpleName());
            return Map.of();
        }
    }

    public Optional<AdminPrincipal> authenticate(String token) {
        if (token == null || token.isBlank()) {
            return Optional.empty();
        }
        return Optional.ofNullable(byTokenHash.get(sha256(token)));
    }

    static String sha256(String value) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8));
            StringBuilder builder = new StringBuilder(digest.length * 2);
            for (byte b : digest) {
                builder.append(String.format("%02x", b));
            }
            return builder.toString();
        } catch (NoSuchAlgorithmException exc) {
            throw new IllegalStateException("SHA-256 unavailable", exc);
        }
    }
}
