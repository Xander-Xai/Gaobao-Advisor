package com.xsuperplay.gaobao.catalog;

/** One staged row supplied by an operator on import creation. */
public record ImportRecordInput(
        Long schoolId,
        Long majorId,
        String province,
        Integer year,
        String batch,
        String subjectType,
        Integer minScore,
        Double avgScore,
        Integer maxScore,
        Integer minRank,
        Integer planCount,
        String standardizedBatch) {
}
