package com.xsuperplay.gaobao.catalog;

import java.util.List;

/** Full batch detail including staged rows and their issues. */
public record ImportBatchDetail(ImportBatchView batch, List<ImportRecordView> records) {
}
