package com.xsuperplay.gaobao.catalog;

import java.util.List;

/**
 * Bounded screening result. ``total`` counts all matching rows; rows with a
 * null rank are counted in ``missingRankCount`` and still returned, never
 * fabricated. ``provenance`` is the dataset snapshot, not an admission claim.
 */
public record ScreeningPage(
        List<AdmissionRecord> items,
        int count,
        long total,
        Long nextCursor,
        boolean hasMore,
        ScreeningQuery query,
        long missingRankCount,
        CatalogMeta provenance) {}
