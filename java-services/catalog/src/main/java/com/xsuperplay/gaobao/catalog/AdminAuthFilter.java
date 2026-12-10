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
import org.springframework.web.util.UriUtils;
import org.springframework.web.util.UrlPathHelper;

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
        String path = requestPath(request);
        return !(path.equals(PATH_PREFIX) || path.startsWith(PATH_PREFIX + "/"));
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
        String requiredRole = requiredRole(request.getMethod(), requestPath(request));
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
        String normalized = normalizePath(path);
        int end = normalized.length();
        while (end > 0 && normalized.charAt(end - 1) == '/') {
            end--;
        }
        int slash = normalized.lastIndexOf('/', end - 1);
        String lastSegment = normalized.substring(slash + 1, end);
        if ("approve".equals(lastSegment) || "reject".equals(lastSegment)) {
            return "reviewer";
        }
        if ("publish".equals(lastSegment)) {
            return "publisher";
        }
        // create and validate are operator actions
        return "operator";
    }

    private static String requestPath(HttpServletRequest request) {
        return UrlPathHelper.defaultInstance.getPathWithinApplication(request);
    }

    /**
     * Matrix parameters and percent-encoding must not change which action the
     * request actually invokes, so the role decision uses the same decoded,
     * semicolon-free path Spring MVC routes on.
     */
    private static String normalizePath(String path) {
        if (path == null) {
            return "";
        }
        StringBuilder stripped = new StringBuilder(path.length());
        boolean inMatrixParameters = false;
        for (int i = 0; i < path.length(); i++) {
            char current = path.charAt(i);
            if (inMatrixParameters) {
                if (current == '/') {
                    inMatrixParameters = false;
                    stripped.append(current);
                }
            } else if (current == ';') {
                inMatrixParameters = true;
            } else {
                stripped.append(current);
            }
        }
        try {
            return UriUtils.decode(stripped.toString(), StandardCharsets.UTF_8);
        } catch (IllegalArgumentException malformed) {
            return stripped.toString();
        }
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
