package com.xsuperplay.gaobao.catalog;

import org.springframework.http.HttpStatus;

/**
 * A controlled API failure with a stable machine-readable code.
 *
 * Request validation and lookup failures use this type so the HTTP surface
 * returns one consistent {@link ApiError} body instead of leaking framework
 * exceptions or SQL details.
 */
public class CatalogException extends RuntimeException {
    private final HttpStatus status;
    private final String code;

    public CatalogException(HttpStatus status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public static CatalogException badRequest(String code, String message) {
        return new CatalogException(HttpStatus.BAD_REQUEST, code, message);
    }

    public static CatalogException notFound(String code, String message) {
        return new CatalogException(HttpStatus.NOT_FOUND, code, message);
    }

    public static CatalogException conflict(String code, String message) {
        return new CatalogException(HttpStatus.CONFLICT, code, message);
    }

    public static CatalogException unauthorized(String code, String message) {
        return new CatalogException(HttpStatus.UNAUTHORIZED, code, message);
    }

    public static CatalogException forbidden(String code, String message) {
        return new CatalogException(HttpStatus.FORBIDDEN, code, message);
    }

    public HttpStatus status() {
        return status;
    }

    public String code() {
        return code;
    }
}
