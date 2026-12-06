package com.xsuperplay.gaobao.catalog;

/** Batch-level projection returned by the admin import API. */
public record ImportBatchView(
        Long id,
        String title,
        String sourceNote,
        String state,
        int version,
        int recordCount,
        int validCount,
        int invalidCount,
        String createdBy,
        String validatedBy,
        String approvedBy,
        String rejectedBy,
        String publishedBy,
        String rejectReason,
        String createdAt,
        String updatedAt,
        String validatedAt,
        String approvedAt,
        String rejectedAt,
        String publishedAt) {
}
