package com.xsuperplay.gaobao.catalog;

/**
 * Boundary-level import payload rejection with a stable machine-readable code.
 *
 * Thrown from the strict JSON deserializers for the import DTOs so unknown
 * fields and explicitly null score fields fail before any staging write.
 */
public class ImportPayloadException extends RuntimeException {
    private final String code;

    public ImportPayloadException(String code, String message) {
        super(message);
        this.code = code;
    }

    public String code() {
        return code;
    }
}
