package com.xsuperplay.gaobao.catalog;

import java.util.LinkedHashSet;
import java.util.List;
import java.util.regex.Pattern;

/**
 * Validated scope for the cross-year rank comparison of one province and one
 * subject type. Cross-year raw scores are not comparable; only {@code min_rank}
 * inside the same province/subject/batch is a descriptive relative-position
 * signal. A bounded span limits query scope but cannot establish that the
 * underlying exam regime stayed the same.
 */
public record RankComparisonQuery(
        String province,
        String subjectType,
        String batch,
        int fromYear,
        int toYear,
        List<Long> schoolIds,
        int limit,
        Long cursor) {

    public static final int MAX_SPAN_YEARS = 10;
    public static final int MAX_SCHOOLS = 10;
    private static final Pattern NUMBER = Pattern.compile("[0-9]{1,19}");

    public static RankComparisonQuery of(
            String province,
            String subjectType,
            String batch,
            Integer fromYear,
            Integer toYear,
            String schoolIds,
            int limit,
            String cursor) {
        String provinceValue = requireText(province, 20, "province");
        String subjectValue = requireText(subjectType, 10, "subject_type");
        String batchValue = requireText(batch, 20, "batch");
        if (fromYear == null || toYear == null) {
            throw CatalogException.badRequest(
                    "YEAR_RANGE_REQUIRED", "from_year and to_year are required");
        }
        if (fromYear < AdmissionQuery.MIN_YEAR || fromYear > AdmissionQuery.MAX_YEAR
                || toYear < AdmissionQuery.MIN_YEAR || toYear > AdmissionQuery.MAX_YEAR) {
            throw CatalogException.badRequest(
                    "INVALID_YEAR",
                    "year must be between " + AdmissionQuery.MIN_YEAR + " and " + AdmissionQuery.MAX_YEAR);
        }
        if (fromYear > toYear) {
            throw CatalogException.badRequest("INVALID_YEAR_RANGE", "from_year must not exceed to_year");
        }
        if (toYear - fromYear + 1 > MAX_SPAN_YEARS) {
            throw CatalogException.badRequest(
                    "INVALID_SPAN", "year span must not exceed " + MAX_SPAN_YEARS + " years");
        }
        List<Long> ids = parseSchoolIds(schoolIds);
        if (limit < 1 || limit > AdmissionQuery.MAX_LIMIT) {
            throw CatalogException.badRequest(
                    "INVALID_LIMIT", "limit must be between 1 and " + AdmissionQuery.MAX_LIMIT);
        }
        return new RankComparisonQuery(
                provinceValue, subjectValue, batchValue, fromYear, toYear, ids, limit, AdmissionQuery.parseCursor(cursor));
    }

    public int spanYears() {
        return toYear - fromYear + 1;
    }

    /** Same comparability contract for every row; not a per-row quality grade. */
    public String comparability() {
        return "DESCRIPTIVE_ONLY_SAME_PROVINCE_SUBJECT_BATCH";
    }

    private static List<Long> parseSchoolIds(String raw) {
        if (raw == null || raw.isBlank()) {
            return List.of();
        }
        String[] parts = raw.split(",", MAX_SCHOOLS + 1);
        if (parts.length > MAX_SCHOOLS) {
            throw CatalogException.badRequest(
                    "INVALID_SCHOOL_IDS", "at most " + MAX_SCHOOLS + " school_ids are allowed");
        }
        var ids = new LinkedHashSet<Long>();
        for (String part : parts) {
            String value = part.trim();
            if (!NUMBER.matcher(value).matches()) {
                throw CatalogException.badRequest("INVALID_SCHOOL_IDS", "school_ids must be positive integers");
            }
            long id;
            try {
                id = Long.parseLong(value);
            } catch (NumberFormatException exc) {
                throw CatalogException.badRequest("INVALID_SCHOOL_IDS", "school_id is out of range");
            }
            if (id < 1) {
                throw CatalogException.badRequest("INVALID_SCHOOL_IDS", "school_ids must be positive integers");
            }
            ids.add(id);
        }
        return List.copyOf(ids);
    }

    private static String requireText(String value, int max, String field) {
        if (value == null || value.trim().isEmpty()) {
            throw CatalogException.badRequest("SCOPE_REQUIRED", field + " is required");
        }
        String trimmed = value.trim();
        if (trimmed.length() > max) {
            throw CatalogException.badRequest("INVALID_PARAMETER", field + " exceeds " + max + " characters");
        }
        return trimmed;
    }
}
