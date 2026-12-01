package com.xsuperplay.gaobao.catalog;

import java.util.List;

/**
 * Provenance and filter vocabulary for the deterministic data view.
 *
 * {@code profile} and {@code synthetic} come from the recorded dataset
 * snapshot, never inferred from a model or from row contents.
 */
public record CatalogMeta(
        String profile,
        String datasetVersion,
        boolean synthetic,
        String sourceNote,
        String generatedAt,
        List<Integer> years,
        List<String> provinces,
        List<String> subjectTypes) {}
