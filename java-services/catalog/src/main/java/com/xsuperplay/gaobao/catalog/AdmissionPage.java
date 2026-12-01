package com.xsuperplay.gaobao.catalog;

import java.util.List;

/** Bounded, cursor-paginated admissions result with its effective query. */
public record AdmissionPage(
        List<AdmissionRecord> items,
        int count,
        long total,
        Long nextCursor,
        boolean hasMore,
        AdmissionQuery query) {}
