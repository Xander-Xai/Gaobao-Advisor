package com.xsuperplay.gaobao.catalog;

import tools.jackson.databind.ObjectMapper;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import org.springframework.stereotype.Component;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Enforces server-side authentication and role-based authorization for the
 * admissions-import admin API.
 *
 * The route-to-role table is authoritative here; the request body is never
 * consulted for identity. Unauthenticated requests get 401, an authenticated
 * actor without the required role gets 403.
 */
@Component
public class AdminAuthFilter extends OncePerRequestFilter {
    static final String PATH_PREFIX = "/api/v1/admin/admissions";
    static final String PRINCIPAL_ATTRIBUTE = "gaobao.adminPrincipal";

    private final AdminTokenRegistry registry;
    private final ObjectMapper objectMapper;

    public AdminAuthFilter(AdminTokenRegistry registry, ObjectMapper objectMapper) {
        this.registry = registry;
        this.objectMapper = objectMapper;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !request.getRequestURI().startsWith(PATH_PREFIX);
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        String token = extractToken(request);
        var principal = registry.authenticate(token);
        if (principal.isEmpty()) {
            writeError(response, HttpServletResponse.SC_UNAUTHORIZED, "UNAUTHENTICATED", "Authentication required");
            return;
        }
        String requiredRole = requiredRole(request.getMethod(), request.getRequestURI());
        if (requiredRole != null && !principal.get().hasRole(requiredRole)) {
            writeError(response, HttpServletResponse.SC_FORBIDDEN, "FORBIDDEN", "Role not permitted for this action");
            return;
        }
        request.setAttribute(PRINCIPAL_ATTRIBUTE, principal.get());
        chain.doFilter(request, response);
    }

    static String requiredRole(String method, String path) {
        if (!"POST".equalsIgnoreCase(method)) {
            return null;
        }
        String normalized = path.endsWith("/") ? path.substring(0, path.length() - 1) : path;
        if (normalized.endsWith("/approve") || normalized.endsWith("/reject")) {
            return "reviewer";
        }
        if (normalized.endsWith("/publish")) {
            return "publisher";
        }
        // create and validate are operator actions
        return "operator";
    }

    private static String extractToken(HttpServletRequest request) {
        String authorization = request.getHeader("Authorization");
        if (authorization != null && authorization.regionMatches(true, 0, "Bearer ", 0, 7)) {
            return authorization.substring(7).trim();
        }
        return request.getHeader("X-Admin-Token");
    }

    private void writeError(HttpServletResponse response, int status, String code, String message)
            throws IOException {
        response.setStatus(status);
        response.setCharacterEncoding(StandardCharsets.UTF_8.name());
        response.setContentType("application/json");
        objectMapper.writeValue(response.getWriter(), new ApiError(code, message));
    }
}
