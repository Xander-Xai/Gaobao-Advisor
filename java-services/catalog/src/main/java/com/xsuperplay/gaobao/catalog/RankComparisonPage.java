package com.xsuperplay.gaobao.catalog;

import java.util.List;

/**
 * Bounded, cursor-paginated cross-year rank comparison.
 *
 * Items keep the existing admission-record grain (school + major + year), so a
 * caller compares the same major across years instead of inventing a synthetic
 * school-level rank. Rows with a NULL {@code min_rank} are excluded from
 * {@code items} but counted in {@code missingRankCount}; they are never given a
 * fabricated rank or silently dropped from the denominator.
 */
public record RankComparisonPage(
        List<AdmissionRecord> items,
        int count,
        long total,
        Long nextCursor,
        boolean hasMore,
        RankComparisonQuery query,
        long missingRankCount,
        String comparability) {}
