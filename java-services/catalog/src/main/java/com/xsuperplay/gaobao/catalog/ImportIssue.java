package com.xsuperplay.gaobao.catalog;

/** A single machine-readable validation finding attached to a staged row. */
public record ImportIssue(String code, String field, String message, String severity) {
    public static final String ERROR = "ERROR";
    public static final String WARNING = "WARNING";

    public static ImportIssue error(String code, String field, String message) {
        return new ImportIssue(code, field, message, ERROR);
    }
}
