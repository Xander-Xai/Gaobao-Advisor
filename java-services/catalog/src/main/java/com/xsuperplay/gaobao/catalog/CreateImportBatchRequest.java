package com.xsuperplay.gaobao.catalog;

import java.util.List;

/** Request body for creating and staging an admissions import batch. */
public record CreateImportBatchRequest(
        String title,
        String sourceNote,
        List<ImportRecordInput> records) {
}
