package com.xsuperplay.gaobao.catalog;

import java.util.regex.Pattern;

/**
 * Validated, immutable query for the deterministic admissions-history read API.
 *
 * Validation lives here rather than in the controller so every caller (HTTP,
 * tests, future internal adapters) shares the same bounds and error codes.
 */
public record AdmissionQuery(
        String province,
        Integer year,
        String subjectType,
        Long schoolId,
        Long majorId,
        Integer minScoreGte,
        Integer minScoreLte,
        Integer minRankGte,
        Integer minRankLte,
        String batch,
        int limit,
        Long cursor) {

    public static final int DEFAULT_LIMIT = 20;
    public static final int MAX_LIMIT = 100;
    public static final int MIN_YEAR = 2000;
    public static final int MAX_YEAR = 2100;
    public static final int MAX_SCORE = 1000;
    private static final Pattern CURSOR = Pattern.compile("[0-9]{1,19}");

    public static AdmissionQuery of(
            String province,
            Integer year,
            String subjectType,
            Long schoolId,
            Long majorId,
            Integer minScoreGte,
            Integer minScoreLte,
            Integer minRankGte,
            Integer minRankLte,
            String batch,
            int limit,
            String cursor) {
        String provinceValue = text(province, 20, "province");
        String subjectValue = text(subjectType, 10, "subject_type");
        String batchValue = text(batch, 20, "batch");
        if (limit < 1 || limit > MAX_LIMIT) {
            throw CatalogException.badRequest("INVALID_LIMIT", "limit must be between 1 and " + MAX_LIMIT);
        }
        int limitValue = limit;
        if (year != null && (year < MIN_YEAR || year > MAX_YEAR)) {
            throw CatalogException.badRequest("INVALID_YEAR", "year must be between " + MIN_YEAR + " and " + MAX_YEAR);
        }
        if (schoolId != null && schoolId < 1) {
            throw CatalogException.badRequest("INVALID_SCHOOL_ID", "school_id must be a positive integer");
        }
        if (majorId != null && majorId < 1) {
            throw CatalogException.badRequest("INVALID_MAJOR_ID", "major_id must be a positive integer");
        }
        validateScore(minScoreGte, "min_score_gte");
        validateScore(minScoreLte, "min_score_lte");
        validateRank(minRankGte, "min_rank_gte");
        validateRank(minRankLte, "min_rank_lte");
        if (minScoreGte != null && minScoreLte != null && minScoreGte > minScoreLte) {
            throw CatalogException.badRequest("INVALID_RANGE", "min_score_gte must not exceed min_score_lte");
        }
        if (minRankGte != null && minRankLte != null && minRankGte > minRankLte) {
            throw CatalogException.badRequest("INVALID_RANGE", "min_rank_gte must not exceed min_rank_lte");
        }
        Long cursorValue = parseCursor(cursor);
        var query = new AdmissionQuery(
                provinceValue, year, subjectValue, schoolId, majorId,
                minScoreGte, minScoreLte, minRankGte, minRankLte, batchValue, limitValue, cursorValue);
        if (!query.hasScope()) {
            throw CatalogException.badRequest(
                    "SCOPE_REQUIRED",
                    "At least one of province, year, subject_type, school_id or major_id is required");
        }
        return query;
    }

    public static AdmissionQuery forSchool(long schoolId, Integer year, String province, String subjectType, int limit, String cursor) {
        if (schoolId < 1) {
            throw CatalogException.badRequest("INVALID_SCHOOL_ID", "school_id must be a positive integer");
        }
        return of(province, year, subjectType, schoolId, null, null, null, null, null, null, limit, cursor);
    }

    public boolean hasScope() {
        return province != null || year != null || subjectType != null || schoolId != null || majorId != null;
    }

    private static Long parseCursor(String cursor) {
        if (cursor == null || cursor.isBlank()) {
            return null;
        }
        String value = cursor.trim();
        if (!CURSOR.matcher(value).matches()) {
            throw CatalogException.badRequest("INVALID_CURSOR", "cursor must be a non-negative integer");
        }
        try {
            return Long.parseLong(value);
        } catch (NumberFormatException exc) {
            throw CatalogException.badRequest("INVALID_CURSOR", "cursor is out of range");
        }
    }

    private static void validateScore(Integer value, String field) {
        if (value != null && (value < 0 || value > MAX_SCORE)) {
            throw CatalogException.badRequest("INVALID_SCORE", field + " must be between 0 and " + MAX_SCORE);
        }
    }

    private static void validateRank(Integer value, String field) {
        if (value != null && value < 0) {
            throw CatalogException.badRequest("INVALID_RANK", field + " must be non-negative");
        }
    }

    private static String text(String value, int max, String field) {
        if (value == null) {
            return null;
        }
        String trimmed = value.trim();
        if (trimmed.isEmpty()) {
            return null;
        }
        if (trimmed.length() > max) {
            throw CatalogException.badRequest("INVALID_PARAMETER", field + " exceeds " + max + " characters");
        }
        return trimmed;
    }
}
