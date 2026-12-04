package com.xsuperplay.gaobao.catalog;

/**
 * Multi-condition deterministic screening query.
 *
 * Read-only: it filters the existing admissions projection by region, subject,
 * year range, school/major, score/rank band and school attributes. It never
 * infers a probability or writes to the database.
 */
public record ScreeningQuery(
        String province,
        String subjectType,
        Integer fromYear,
        Integer toYear,
        Long schoolId,
        Long majorId,
        String batch,
        Integer minScoreGte,
        Integer minScoreLte,
        Integer minRankGte,
        Integer minRankLte,
        String level,
        String schoolType,
        Integer limit,
        Long cursor) {

    public static final int DEFAULT_LIMIT = 20;
    public static final int MAX_LIMIT = 100;
    public static final int MAX_YEAR_SPAN = 10;

    public ScreeningQuery {
        if (province == null || province.isBlank()) {
            throw CatalogException.badRequest("SCOPE_REQUIRED", "province and subject_type are required");
        }
        if (subjectType == null || subjectType.isBlank()) {
            throw CatalogException.badRequest("SCOPE_REQUIRED", "province and subject_type are required");
        }
        province = province.strip();
        subjectType = subjectType.strip();
        if (batch != null) {
            batch = batch.strip();
        }
        if (level != null) {
            level = level.strip();
        }
        if (schoolType != null) {
            schoolType = schoolType.strip();
        }
        if (fromYear != null && (fromYear < 2000 || fromYear > 2100)) {
            throw CatalogException.badRequest("INVALID_YEAR", "year must be between 2000 and 2100");
        }
        if (toYear != null && (toYear < 2000 || toYear > 2100)) {
            throw CatalogException.badRequest("INVALID_YEAR", "year must be between 2000 and 2100");
        }
        if (fromYear != null && toYear != null) {
            if (fromYear > toYear) {
                throw CatalogException.badRequest("INVALID_RANGE", "from_year must not exceed to_year");
            }
            if (toYear - fromYear > MAX_YEAR_SPAN) {
                throw CatalogException.badRequest("INVALID_RANGE", "year span is too large");
            }
        }
        if (schoolId != null && schoolId <= 0) {
            throw CatalogException.badRequest("INVALID_SCOPE", "school_id must be positive");
        }
        if (majorId != null && majorId <= 0) {
            throw CatalogException.badRequest("INVALID_SCOPE", "major_id must be positive");
        }
        if (minScoreGte != null && (minScoreGte < 0 || minScoreGte > 1000)) {
            throw CatalogException.badRequest("INVALID_SCORE", "min_score must be between 0 and 1000");
        }
        if (minScoreLte != null && (minScoreLte < 0 || minScoreLte > 1000)) {
            throw CatalogException.badRequest("INVALID_SCORE", "min_score must be between 0 and 1000");
        }
        if (minScoreGte != null && minScoreLte != null && minScoreGte > minScoreLte) {
            throw CatalogException.badRequest("INVALID_RANGE", "min_score_gte must not exceed min_score_lte");
        }
        if (minRankGte != null && minRankGte < 0) {
            throw CatalogException.badRequest("INVALID_RANK", "min_rank must be non-negative");
        }
        if (minRankLte != null && minRankLte < 0) {
            throw CatalogException.badRequest("INVALID_RANK", "min_rank must be non-negative");
        }
        if (minRankGte != null && minRankLte != null && minRankGte > minRankLte) {
            throw CatalogException.badRequest("INVALID_RANGE", "min_rank_gte must not exceed min_rank_lte");
        }
        if (limit == null) {
            limit = DEFAULT_LIMIT;
        }
        if (limit < 1 || limit > MAX_LIMIT) {
            throw CatalogException.badRequest("INVALID_LIMIT", "limit must be between 1 and " + MAX_LIMIT);
        }
        if (cursor != null && cursor < 0) {
            throw CatalogException.badRequest("INVALID_CURSOR", "cursor must be non-negative");
        }
    }
}
