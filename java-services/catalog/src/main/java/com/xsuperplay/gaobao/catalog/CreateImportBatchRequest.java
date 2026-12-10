package com.xsuperplay.gaobao.catalog;

import com.fasterxml.jackson.annotation.JsonAnySetter;
import java.util.List;

/** Request body for creating and staging an admissions import batch. */
public record CreateImportBatchRequest(
        String title,
        String sourceNote,
        List<ImportRecordInput> records) {

    @JsonAnySetter
    public void rejectUnknownField(String name, Object value) {
        throw new ImportPayloadException("UNKNOWN_IMPORT_FIELD", "Unknown import field '" + name + "'");
    }
}
