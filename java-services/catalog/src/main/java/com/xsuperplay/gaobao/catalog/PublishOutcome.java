package com.xsuperplay.gaobao.catalog;

/** Result of a successful publish transaction. */
public record PublishOutcome(
        Long batchId,
        String state,
        int publishedRecords,
        int insertedCount,
        int updatedCount) {
}
