package com.xsuperplay.gaobao.catalog;

/**
 * One deterministic admission-history row.
 *
 * {@code majorId} is null for institution-level rows; callers must not join
 * school-level and major-level rows as if they had the same grain.
 */
public record AdmissionRecord(
        long id,
        long schoolId,
        String schoolName,
        Long majorId,
        String majorName,
        String province,
        int year,
        String batch,
        String standardizedBatch,
        String subjectType,
        Integer minScore,
        Double avgScore,
        Integer maxScore,
        Integer minRank,
        Integer planCount,
        String dataSourceNote,
        boolean synthetic) {}
