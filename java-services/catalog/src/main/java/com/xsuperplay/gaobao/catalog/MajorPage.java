package com.xsuperplay.gaobao.catalog;

import java.util.List;

/** Bounded, cursor-paginated major catalogue result. */
public record MajorPage(
        List<MajorSummary> items,
        int count,
        long total,
        Long nextCursor,
        boolean hasMore) {}
