package com.xsuperplay.gaobao.catalog;

import java.util.List;

/** Projection of one staged import row plus its validation findings. */
public record ImportRecordView(
        Long id,
        int rowNo,
        Long schoolId,
        Long majorId,
        String province,
        Integer year,
        String batch,
        String standardizedBatch,
        String subjectType,
        Integer minScore,
        Double avgScore,
        Integer maxScore,
        Integer minRank,
        Integer planCount,
        String validationStatus,
        List<ImportIssue> issues) {
}
